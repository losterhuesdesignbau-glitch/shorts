import test from 'node:test';
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { reelDashboard } from '../src/reels.js';
import { reelCoverDashboard } from '../src/covers.js';
const origin='https://dashboard.test', path='/api/reels';
const video=new Uint8Array(100000).fill(3), sha=createHash('sha256').update(video).digest('hex');
const source='b'.repeat(64), id='ri-'+source;
const caption='What color is hiding under mud?\n\nCredits: Eric Chadwick; Provo rossi. CC BY 4.0.\nhttps://creativecommons.org/licenses/by/4.0/\n#GuessTheColor';
const m={version:1,sha,source,script:caption,title:'Guess the Color 01',series:'dirt2gloss',duration:15,frames:450,size:video.length};
function input(manifest){
 return new Request(origin+path,{method:'POST',headers:{origin,'content-type':'video/mp4','content-length':String(video.length),'x-reel':Buffer.from(JSON.stringify(manifest)).toString('base64')},body:video})
}
function mock(){
 let row=null, writes=0;const objects=new Map();
 return { get row(){return row},get writes(){return writes},objects,
  DB:{prepare(sql){
   return{all:async()=>({results:[]}),bind(...args){return{
    first:async()=>row,
    all:async()=>({results:[]}),
    run:async()=>{if(sql.startsWith('INSERT OR IGNORE INTO reel_imports')){row={id:args[0],sha:args[1],size:args[2],storage_key:args[3],metadata:args[4],state:'private'};} return {meta:{changes:1}};}
   }}}
  }},
  VIDEOS:{head:async k=>objects.get(k),get:async k=>objects.get(k),put:async(k,body,opt)=>{writes++;const bytes=new Uint8Array(await new Response(body).arrayBuffer());objects.set(k,{body:bytes,size:bytes.length,customMetadata:opt.customMetadata});return {size:bytes.length}}}
 };
}
test('accepts 15s/450 frames only in DIRT2GLOSS and retains complete credits on every platform',async()=>{
 const e=mock();
 for(const wrong of [{...m,series:'miitown-games'},{...m,frames:360},{...m,duration:14},{...m,duration:60,frames:450}]){
  await assert.rejects(reelDashboard(e,input(wrong),path),err=>err.status===400);
 }
 assert.equal(e.writes,0);
 const res=await reelDashboard(e,input(m),path);assert.equal((await res.json()).id,id);
 const md=JSON.parse(e.row.metadata);
 assert.equal(md.title,'Guess the Color 01 | DIRT2GLOSS');
 for(const text of [md.instagram.caption,md.youtube.description,md.tiktok.title])assert.ok(text.startsWith(caption));
 assert.ok(!md.title.includes('MiiTown'));
 const duplicate=await reelDashboard(e,input(m),path);
 assert.equal((await duplicate.json()).duplicate,true);assert.equal(e.writes,1);
});
test('accepts 14s/420 frames only with the car series profile',async()=>{
 const e=mock();
 for(const wrong of [{...m,duration:14,frames:419},{...m,duration:14,frames:420,series:'miitown-games'},{...m,duration:13,frames:390}]){
  await assert.rejects(reelDashboard(e,input(wrong),path),err=>err.status===400);
 }
 assert.equal(e.writes,0);
 const res=await reelDashboard(e,input({...m,duration:14,frames:420,title:'3:07 AM'}),path);
 assert.equal((await res.json()).id,id);
 assert.equal(JSON.parse(e.row.metadata).title,'3:07 AM | DIRT2GLOSS');
});
test('custom DIRT2GLOSS cover is scoped to the reel and never changes the MiiTown template',async()=>{
 const e=mock(); await reelDashboard(e,input(m),path);
 const original=Uint8Array.of(1,2,3);
 e.objects.set('dashboard-assets/miitown/series-cover-v1.jpg',{body:original});
 const jpeg=Uint8Array.from([255,216,255,192,0,17,8,7,128,4,56,3,1,17,0,2,17,0,3,17,0,255,218,0,12,3,1,0,2,0,3,0,0,63,0,0,255,217]);
 const url=new URL(origin+path+'/'+id+'/cover');
 const req=new Request(url,{method:'PUT',headers:{origin,'content-type':'image/jpeg'},body:jpeg});
 assert.equal((await (await reelCoverDashboard(e,req,url,id)).json()).attached,true);
 assert.deepEqual(e.objects.get('dashboard-assets/miitown/series-cover-v1.jpg').body,original);
 assert.equal(e.objects.size,3);
});
