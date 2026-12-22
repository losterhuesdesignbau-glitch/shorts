import test from 'node:test';
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { runInNewContext } from 'node:vm';
import { coverDashboard, reelCoverDashboard, reelCoverIsAttached, issueReelCoverPath, serveReelCover } from '../src/covers.js';

const endpoint='https://dashboard.test/api/covers/miitown-template';
// Minimal JPEG segment structure for shape validation; R2 write/read does not decode pixels.
const jpeg = Uint8Array.from([
  255,216,255,192,0,17,8,7,128,4,56,3,1,17,0,2,17,0,3,17,0,
  255,218,0,12,3,1,0,2,0,3,0,0,63,0,0,255,217,
]);
const req=(method,headers={},body)=>new Request(endpoint,{method,headers,body,duplex:'half'});
const saveHeaders={origin:'https://dashboard.test','content-type':'image/jpeg','x-vf':'1'};

test('private cover template save, reload, and safe headers', async () => {
  const values=new Map();
  const env={VIDEOS:{
    put:(key,bytes)=>values.set(key,bytes),
    get:key=>values.has(key)?{body:values.get(key)}:null,
  }};
  const hit = r=>coverDashboard(env,r,new URL(r.url));
  await assert.rejects(hit(req('GET')), e=>e.status===404);
  assert.deepEqual(await (await hit(req('PUT',saveHeaders,jpeg))).json(), {ok:true});
  assert.equal(values.size,1);
  assert.match([...values.keys()][0], /^dashboard-assets\/miitown\//);
  const loaded=await hit(req('GET'));
  assert.equal(loaded.headers.get('cache-control'),'private, no-store');
  assert.equal(loaded.headers.get('cross-origin-resource-policy'),'same-origin');
  assert.deepEqual(new Uint8Array(await loaded.arrayBuffer()),jpeg);
});

test('rejects foreign/missing origin, unexpected methods and types, oversize bodies and wrong JPEG geometry', async () => {
  const env={VIDEOS:{put:()=>assert.fail('rejected content must not write')}};
  const hit = r=>coverDashboard(env,r,new URL(r.url));
  await assert.rejects(hit(req('PUT',{'content-type':'image/jpeg'},jpeg)),e=>e.status===403);
  await assert.rejects(hit(req('PUT',{...saveHeaders,origin:'https://unrelated.test'},jpeg)),e=>e.status===403);
  await assert.rejects(hit(req('DELETE',saveHeaders)),e=>e.status===405);
  await assert.rejects(hit(req('PUT',{...saveHeaders,'content-type':'text/html'},jpeg)),e=>e.status===415);
  await assert.rejects(hit(req('PUT',{...saveHeaders,'content-length':'2000001'},jpeg)),e=>e.status===413);
  const body=new ReadableStream({start(c){c.enqueue(new Uint8Array(2_000_001));c.close();}});
  await assert.rejects(hit(req('PUT',saveHeaders,body)),e=>e.status===413);
  const wrong=jpeg.slice();wrong[10]=55;
  await assert.rejects(hit(req('PUT',saveHeaders,wrong)),e=>e.status===400);
});

test('dashboard hooks the module only behind the existing authenticated CSRF guard', async () => {
  const src=await readFile(new URL('../src/index.js',import.meta.url),'utf8');
  const start=src.indexOf('if (path.startsWith(\'/api/\'))');
  assert.ok(start>=0);
  const route=src.slice(start,src.indexOf('return dashboardApi',start));
  assert.match(route,/isLoggedIn[\s\S]*CSRF-Schutz[\s\S]*\/api\/covers\/miitown-template/);
  assert.equal(src.match(/\/api\/covers\/miitown-template/g).length,1);
});

test('dashboard builds different title versions, keeps an override, resets, and never invokes publishing', async () => {
  const html=await readFile(new URL('../src/dashboard.html',import.meta.url),'utf8');
  const source=html.slice(html.indexOf('function mountCoverStudio()'),html.indexOf('AFTER.reels ='));
  const requests=[], labels=[], elements=new Map();
  const el=id=>{
    if(!elements.has(id))elements.set(id,{
      value:'',isConnected:true,addEventListener(name,cb){this[name]=cb;},
      setAttribute(){},hasAttribute(name){return !!this[name];},
      removeAttribute(name){delete this[name];},
      getContext:()=>new Proxy({}, {get(obj,k){return k==='measureText'?()=>({width:200}):
        k==='fillText'?(title)=>labels.push(title):()=>{};}}),
      toBlob(cb){cb(new Blob([jpeg],{type:'image/jpeg'}));},
    });
    return elements.get(id);
  };
  class Reader {readAsDataURL(){this.result='data:image/jpeg;base64,abc';this.onload();}}
  class Img {constructor(){this.naturalWidth=1080;this.naturalHeight=1920;}set src(v){this.onload();}}
  const corsFetch=async(...args)=>{requests.push(args);return new Response(jpeg);};
  const app=runInNewContext(source+'\nmountCoverStudio()',{$:el,fetch:corsFetch,FileReader:Reader,Image:Img,URL});
  await new Promise(resolve=>setImmediate(resolve));
  app.select('report:1','Tilt Room');
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(labels.at(-1),'TILT ROOM');
  assert.equal(el('#coverDownload').download,'MiiTown-Games-Tilt-Room.jpg');
  assert.match(el('#coverDownload').href,/^blob:/);
  el('#coverTitle').value='Tilted Tonight';el('#coverTitle').input();
  app.select('ri-1','Tilt Room','report:1');
  assert.equal(labels.at(-1),'TILTED TONIGHT');
  el('#coverReset').onclick();assert.equal(labels.at(-1),'TILT ROOM');
  app.select('ri-2','Last Grip Express');assert.equal(labels.at(-1),'LAST GRIP EXPRESS');
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(el('#coverDownload').download,'MiiTown-Games-Last-Grip-Express.jpg');
  URL.revokeObjectURL(el('#coverDownload').href);
  const id='ri-'+'a'.repeat(64), other='ri-'+'b'.repeat(64);
  app.select(id,'Tilt Room');
  app.bindReel(id,'Tilt Room',false);
  await assert.rejects(app.attach(other),/ausgewählten/);
  await app.attach(id);
  await app.attach(id,true); // no duplicate write for an unchanged cover
  assert.deepEqual(requests.map(([path,options])=>[path,options?.method]),
    [['/api/covers/miitown-template',undefined],['/api/reels/'+id+'/cover','PUT']]);
  assert.equal(requests[1][1].headers['x-vf'],'1');
  assert.equal(requests[1][1].body.type,'image/jpeg');
  URL.revokeObjectURL(el('#coverDownload').href);
  app.bindReel(other,'Guess the Color 01',false,true);
  assert.equal(el('#coverDownload').hidden,true);
  await assert.rejects(app.attach(other),/eigenes DIRT2GLOSS-JPG/);
  const ownCover=new Blob([jpeg],{type:'image/jpeg'});
  el('#coverReelFile').files=[ownCover];
  el('#coverReelFile').onchange();
  await app.attach(other);
  assert.equal(requests.at(-1)[0],'/api/reels/'+other+'/cover');
  assert.equal(requests.at(-1)[1].body,ownCover);
  assert.equal(requests.filter(([path,options])=>path==='/api/covers/miitown-template' && options?.method==='PUT').length,0);
});

test('private per-reel asset; transfer grants require exact claimed platform and remain short-lived', async () => {
  const id='ri-'+'a'.repeat(64), other='ri-'+'b'.repeat(64);
  const title='Tilt Room | MiiTown Games', nonce='run1';
  const picture=new Map(), claims=new Map();
  let dbState='private', writes=0;
  const env={VF_WEBHOOK_SECRET:'isolated-test-fixture',
    DB:{prepare(sql){return{bind(key,p){return{first:async()=>{
      if(key!==id)return null;
      if(sql.includes("i.state='sending'"))return dbState==='sending' && claims.has(p)?{nonce:claims.get(p)}:null;
      return {state:dbState,metadata:JSON.stringify({title}),instagram_state:'unknown',instagram_remote:null};
    }};}};}},
    VIDEOS:{
      put:(key,bytes,opts)=>{writes++;picture.set(key,{body:bytes,size:bytes.length,customMetadata:opts.customMetadata});},
      get:key=>picture.get(key),head:key=>picture.get(key),
    }
  };
  const path='/api/reels/'+id+'/cover';
  const send=(method,headers=saveHeaders,body)=>{
    const u=new URL(path,endpoint);
    return reelCoverDashboard(env,new Request(u,{method,headers,body,duplex:'half'}),u,id);
  };
  assert.equal(await reelCoverIsAttached(env,id),false);
  await send('PUT',saveHeaders,jpeg);
  assert.equal(await reelCoverIsAttached(env,id),true);
  assert.equal(await reelCoverIsAttached(env,other),false);
  assert.equal((await (await send('PUT',saveHeaders,jpeg)).json()).unchanged,true);
  assert.equal(writes,1);
  assert.deepEqual(new Uint8Array(await (await send('GET')).arrayBuffer()),jpeg);
  const time=Date.now();
  assert.equal(await issueReelCoverPath(env,id,'instagram',nonce,time),null);
  dbState='scheduled';
  await assert.rejects(send('PUT',saveHeaders,jpeg),e=>e.status===409);
  dbState='sending';
  claims.set('instagram',nonce);
  assert.equal(await issueReelCoverPath(env,id,'youtube',nonce,time),null);
  const sig=await issueReelCoverPath(env,id,'instagram',nonce,time);
  assert.match(sig,/^\/c\/\d{10}\/[a-f0-9]{64}\/ri-[a-f0-9]{64}\/instagram\/[a-f0-9]{64}\.jpg$/);
  const serve=(relative,now=time,method='GET')=>{
    const u=new URL(relative,endpoint);
    return serveReelCover(env,new Request(u,{method}),u,now);
  };
  const good=await serve(sig);
  assert.equal(good.headers.get('cache-control'),'private, no-store');
  assert.equal((await serve(sig,time,'HEAD')).headers.get('content-length'),String(jpeg.length));
  assert.deepEqual(new Uint8Array(await good.arrayBuffer()),jpeg);
  await assert.rejects(serve('/c/'+id+'.jpg'),e=>e.status===404);
  await assert.rejects(serve(sig,time+1_201_000),e=>e.status===410);
  claims.set('youtube',nonce);
  await assert.rejects(serve(sig.replace('/instagram/','/youtube/')),e=>e.status===403);
  await assert.rejects(serve(sig.replace(id,other)),e=>e.status===403);
  const item=[...picture.values()][0];
  const savedDigest=item.customMetadata.digest;item.customMetadata.digest='b'.repeat(64);
  await assert.rejects(serve(sig),e=>e.status===404);
  item.customMetadata.digest=savedDigest;
  claims.set('instagram','later-run');
  await assert.rejects(serve(sig),e=>e.status===403);
  claims.set('instagram',nonce);dbState='result';
  await assert.rejects(serve(sig),e=>e.status===403);
});

test('TikTok derived delivery URL grants only the exact asset for an eligible TikTok job', async()=>{
  const {coveredTikTokAsset}=await import('../src/covers.js');
  const {hmacHex}=await import('../src/util.js');
  const id='ri-'+'a'.repeat(64),digest='b'.repeat(64),time=Date.now(),exp=Math.floor(time/1000)+21600;
  let eligible=true,matching=true,exists=true;
  const env={VF_WEBHOOK_SECRET:'fixture',
    DB:{prepare(sql){assert.match(sql,/r.platform='tiktok'/);return{bind(key){return{first:async()=>eligible&&key===id?{metadata:JSON.stringify({title:'Tilt Room | MiiTown Games'})}:null};}};}},
    VIDEOS:{head:async(key)=>key.startsWith('dashboard-assets/')?{customMetadata:{digest:matching?digest:'c'.repeat(64)}}:
      exists&&key==='reels/tiktok/'+id+'/'+digest+'.mp4'?{size:100000,httpMetadata:{contentType:'video/mp4'}}:null}};
  const sig=await hmacHex(env.VF_WEBHOOK_SECRET,`media.tiktok.${id}.${digest}.${exp}`);
  const relative=`/mt/${exp}/${sig}/${id}/${digest}.mp4`;
  const serve=(path=relative,method='GET',now=time)=>{const u=new URL(path,endpoint);return coveredTikTokAsset(env,new Request(u,{method}),u,now);};
  assert.equal((await serve()).storage_key,'reels/tiktok/'+id+'/'+digest+'.mp4');
  assert.equal((await serve(relative,'HEAD')).size,100000);
  await assert.rejects(serve(relative,'PUT'),e=>e.status===404);
  await assert.rejects(serve(relative.replace(sig,'d'.repeat(64))),e=>e.status===403);
  await assert.rejects(serve(relative,'GET',time+21601*1000),e=>e.status===410);
  eligible=false;await assert.rejects(serve(),e=>e.status===404);
  eligible=true;matching=false;await assert.rejects(serve(),e=>e.status===404);
  matching=true;exists=false;await assert.rejects(serve(),e=>e.status===404);
});
