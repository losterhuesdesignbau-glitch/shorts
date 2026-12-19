import test from 'node:test';
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { runInNewContext } from 'node:vm';
import { coverDashboard } from '../src/covers.js';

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
  assert.deepEqual(requests.map(([path])=>path),['/api/covers/miitown-template']);
});
