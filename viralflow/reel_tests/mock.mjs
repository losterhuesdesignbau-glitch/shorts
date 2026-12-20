// Loopback only. No live bindings, OAuth or GitHub. Requires Node 24.
import { registerHooks } from 'node:module';
import { readFileSync, writeFileSync, mkdirSync } from 'node:fs';
import { DatabaseSync } from 'node:sqlite';
import { createServer } from 'node:http';
import { createHash } from 'node:crypto';
import { createInterface } from 'node:readline';
import { join } from 'node:path';
import assert from 'node:assert/strict';
registerHooks({load(url,context,next){
  if (url.endsWith('.html'))return {format:'module',shortCircuit:true,source:'export default '+JSON.stringify(readFileSync(new URL(url),'utf8'))};
  return next(url,context);
}});
const worker=(await import('../worker/src/index.js')).default;
const { reelCron }=await import('../worker/src/reels.js');
const db=new DatabaseSync(':memory:');
const schema=readFileSync(new URL('../worker/schema.sql',import.meta.url),'utf8');
db.exec(schema); db.exec(schema);
for(const platform of ['instagram','youtube']){
  db.prepare("INSERT INTO connections VALUES (?,?,?,'mock','','','')").run(platform,platform+'01',platform);
}
const DB={
  prepare(sql){
    const query=db.prepare(sql);
    return {bind(...args){return {
      first:()=>Promise.resolve(query.get(...args) || null),
      all:()=>Promise.resolve({results:query.all(...args)}),
      run:()=>Promise.resolve({meta:query.run(...args)})
    }},all(){return this.bind().all()},first(){return this.bind().first()}};
  },
  async batch(statements){
    db.exec('BEGIN');
    try{const out=await Promise.all(statements.map(x=>x.run()));db.exec('COMMIT');return out}
    catch(e){db.exec('ROLLBACK');throw e}
  }
};
const tasks=[], coverObjects=new Map();
globalThis.fetch=async(url,options)=>{
  assert.match(url,/^https:\/\/api.github.com\/repos\/mock\/mock\/dispatches$/);
  const event=JSON.parse(options.body);
  assert.equal(event.event_type,'vf-reel');
  tasks.push(event.client_payload);
  return new Response(null,{status:204});
};
const bucket=process.argv[2];
mkdirSync(join(bucket,'reels'),{recursive:true});
const env={DB,DASHBOARD_PASSWORD:'local-test',SESSION_SECRET:'local-test-session',VF_WEBHOOK_SECRET:'local-test-hmac',
  GITHUB_TOKEN:'mock',GITHUB_REPO:'mock/mock',
  VIDEOS:{
    head:k=>coverObjects.get(k) || null,
    get:k=>coverObjects.get(k) || null,
    async put(k,bytes,opts){
    if(k.startsWith('dashboard-assets/')){
      const body=Buffer.from(await new Response(bytes).arrayBuffer());
      const info={size:body.length,customMetadata:opts.customMetadata,body};
      coverObjects.set(k,info);
      return info;
    }
    assert.match(k,/^reels\/[a-f0-9]{64}\.mp4$/);
    const body=Buffer.from(await new Response(bytes).arrayBuffer());
    assert.equal(createHash('sha256').update(body).digest('hex'),opts.sha256);
    writeFileSync(join(bucket,k),body);
    return {size:body.length};
  }}};
const server=createServer(async(req,res)=>{
  const params={method:req.method,headers:req.headers};
  if(req.method==='POST'){params.body=req;params.duplex='half'}
  const reply=await worker.fetch(new Request('http://127.0.0.1:'+server.address().port+req.url,params),env,{});
  res.writeHead(reply.status,Object.fromEntries(reply.headers));
  res.end(Buffer.from(await reply.arrayBuffer()));
});
server.listen(0,'127.0.0.1',()=>console.log(server.address().port));
for await (const line of createInterface({input:process.stdin})) {
  if(line==='pop'){console.log(JSON.stringify(tasks.shift()||null));continue}
  if(line==='due'){
    const now=new Date();
    const hhmm=now.toISOString().slice(11,16);
    for(const [k,v] of Object.entries({slots:[hhmm],timezone:'UTC',platform_slots:{tiktok:[hhmm]}}))
      db.prepare('INSERT OR REPLACE INTO settings VALUES (?,?)').run(k,JSON.stringify(v));
    db.prepare("UPDATE reel_imports SET slot=? WHERE state='scheduled'").run(now.toISOString());
    await Promise.all([reelCron(env),reelCron(env)]);
  }
  if(line==='pause'||line==='resume')db.prepare("INSERT OR REPLACE INTO settings VALUES ('engine2_paused',?)").run(JSON.stringify(line==='pause'));
  if(line==='count') {
    console.log(JSON.stringify(['videos','publications','episodes','reel_imports','reel_results'].map(t=>db.prepare('SELECT COUNT(*) n FROM '+t).get().n)));
    continue;
  }
  if(line==='quit'){server.close();break}
  console.log('true');
}
