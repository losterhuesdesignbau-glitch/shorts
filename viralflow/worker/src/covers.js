import { HttpError, json, hmacHex, safeEqual } from './util.js';

const KEY = 'dashboard-assets/miitown/series-cover-v1.jpg';
const MAX_BYTES = 2_000_000;
const WIDTH = 1080;
const HEIGHT = 1920;
const UNSTORED = 'Noch keine MiiTown-Vorlage gespeichert';

// Enforce the profile before storing any user-supplied bytes. Browser renders and
// re-encodes the source to a standard 1080 × 1920 baseline/extended/progressive JPEG.
function portraitJpeg(data) {
  if (data.length < 24 || data[0] !== 0xff || data[1] !== 0xd8 ||
      data.at(-2) !== 0xff || data.at(-1) !== 0xd9) return false;
  const u16 = i => data[i] * 256 + data[i + 1];
  let shape = false;
  for (let i = 2; i + 4 < data.length;) {
    if (data[i++] !== 0xff) return false;
    while (data[i] === 0xff) i++;
    const marker = data[i++];
    if (!(marker >= 0xc0 && marker <= 0xfe) || marker === 0xd8 || marker === 0xd9 ||
        (marker >= 0xd0 && marker <= 0xd7)) return false;
    const length = u16(i);
    if (!Number.isInteger(length) || length < 2 || i + length > data.length - 2) return false;
    if ([0xc0, 0xc1, 0xc2].includes(marker)) {
      if (shape || length < 11 || data[i + 2] !== 8 || u16(i + 3) !== HEIGHT ||
          u16(i + 5) !== WIDTH || data[i + 7] !== 3 || length !== 17) return false;
      shape = true;
    }
    if (marker === 0xda) return shape && length >= 8 && i + length < data.length - 2;
    i += length;
  }
  return false;
}

async function coverBytes(req) {
  if (req.headers.get('content-type') !== 'image/jpeg' || req.headers.has('content-encoding')) {
    throw new HttpError(415, 'Bitte ein JPEG im Hochformat verwenden');
  }
  const header = req.headers.get('content-length');
  const expected = header === null ? null : Number(header);
  if (expected !== null && (!Number.isInteger(expected) || expected < 1 || expected > MAX_BYTES)) {
    throw new HttpError(413, 'Die Vorlage darf maximal 2 MB groß sein');
  }
  const reader = req.body?.getReader();
  if (!reader) throw new HttpError(400, 'Vorlage fehlt');
  const chunks = [];
  let length = 0;
  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      length += value.byteLength;
      if (length > MAX_BYTES || (expected !== null && length > expected)) {
        await reader.cancel();
        throw new HttpError(413, 'Die Vorlage darf maximal 2 MB groß sein');
      }
      chunks.push(value);
    }
  } finally {
    reader.releaseLock();
  }
  if (expected !== null && length !== expected) throw new HttpError(400, 'Unvollständige Vorlage');
  const bytes = new Uint8Array(length);
  let offset = 0;
  for (const chunk of chunks) { bytes.set(chunk, offset); offset += chunk.length; }
  if (!portraitJpeg(bytes)) throw new HttpError(400, 'Die Vorlage muss ein gültiges JPEG mit 1080 × 1920 Pixeln sein');
  return bytes;
}

// Invoked only inside the dashboard's session-authenticated, CSRF-checked /api block.
export async function coverDashboard(env, req, url) {
  if (req.method === 'GET') {
    const object = await env.VIDEOS.get(KEY);
    if (!object) throw new HttpError(404, UNSTORED);
    return new Response(object.body, { headers: {
      'content-type': 'image/jpeg', 'cache-control': 'private, no-store', 'cross-origin-resource-policy': 'same-origin',
    } });
  }
  if (req.method !== 'PUT') throw new HttpError(405, 'Methode nicht erlaubt');
  if (req.headers.get('origin') !== url.origin) throw new HttpError(403, 'Ursprung nicht erlaubt');
  const bytes = await coverBytes(req);
  await env.VIDEOS.put(KEY, bytes, { httpMetadata: { contentType: 'image/jpeg', cacheControl: 'private, no-store' } });
  return json({ ok: true }, 200, { 'cache-control': 'private, no-store' });
}

const RID = /^ri-[a-f0-9]{64}$/;
const DIGEST = /^[a-f0-9]{64}$/;
const TTL = 1200;
const channelAllowed = p => ['instagram','youtube','tiktok'].includes(p);
const allowsReelCover = row => !!row && / \| (MiiTown Games|DIRT2GLOSS)$/.test(JSON.parse(row.metadata).title);
const reelKey = id => 'dashboard-assets/miitown/reels/'+id+'.jpg';
const imageHeaders = { 'content-type': 'image/jpeg', 'cache-control': 'private, no-store', 'cross-origin-resource-policy': 'same-origin' };
const coverMessage = (id, p, digest, nonce, exp) => `reel-cover.v1.${id}.${p}.${digest}.${nonce}.${exp}`;
const activeClaim = (env,id,p) => env.DB.prepare(
  "SELECT i.nonce FROM reel_imports i JOIN reel_results r ON r.reel=i.id WHERE i.id=? AND i.state='sending' AND i.nonce IS NOT NULL AND r.platform=? AND r.state IN ('uploading','pending','queued','sent','public')"
).bind(id,p).first();

async function coverDigest(bytes) {
  return [...new Uint8Array(await crypto.subtle.digest('SHA-256',bytes))]
    .map(x=>x.toString(16).padStart(2,'0')).join('');
}

export async function reelCoverIsAttached(env,id) {
  if(!RID.test(id)) return false;
  const object = await env.VIDEOS.head(reelKey(id));
  return DIGEST.test(object?.customMetadata?.digest || '');
}

// Never accepts an arbitrary object key, publication ID, or external image URL.
export async function reelCoverDashboard(env,req,url,id) {
  if(!RID.test(id)) throw new HttpError(404,'Cover unbekannt');
  const row=await env.DB.prepare("SELECT i.state,i.metadata, r.state AS instagram_state,r.remote AS instagram_remote FROM reel_imports i LEFT JOIN reel_results r ON r.reel=i.id AND r.platform='instagram' WHERE i.id=?").bind(id).first();
  if(!allowsReelCover(row)) throw new HttpError(404,'Reel unbekannt');
  if(req.method==='GET'){
    const object=await env.VIDEOS.get(reelKey(id));
    if(!object)throw new HttpError(404,'Noch kein Cover gespeichert');
    return new Response(object.body,{headers:imageHeaders});
  }
  if(req.method!=='PUT')throw new HttpError(405,'Methode nicht erlaubt');
  if(req.headers.get('origin')!==url.origin)throw new HttpError(403,'Ursprung nicht erlaubt');
  const canWrite = ['private','blocked','ready'].includes(row.state) ||
    (row.state==='result' && ['unknown','retry_unknown','failed'].includes(row.instagram_state) && !row.instagram_remote);
  if(!canWrite)throw new HttpError(409,'Das Reel ist eingeplant oder wird bereits übertragen');
  const bytes=await coverBytes(req);
  const digest=await coverDigest(bytes);
  const prior=await env.VIDEOS.head(reelKey(id));
  if(prior?.customMetadata?.digest!==digest)
    await env.VIDEOS.put(reelKey(id),bytes,{customMetadata:{digest},httpMetadata:{contentType:'image/jpeg',cacheControl:'private, no-store'}});
  return json({attached:true,unchanged:prior?.customMetadata?.digest===digest},200,{'cache-control':'private, no-store'});
}

// Called only after reelEngine enforces the exact target and atomically claims it.
export async function issueReelCoverPath(env,id,p,nonce,at=Date.now()) {
  if(!RID.test(id) || !channelAllowed(p) || typeof nonce!=='string') return null;
  const [claim,object]=await Promise.all([activeClaim(env,id,p),env.VIDEOS.head(reelKey(id))]);
  const digest=object?.customMetadata?.digest || '';
  if(claim?.nonce!==nonce || !DIGEST.test(digest))return null;
  const exp=Math.floor(at/1000)+TTL;
  const sig=await hmacHex(env.VF_WEBHOOK_SECRET,coverMessage(id,p,digest,nonce,exp));
  return `/c/${exp}/${sig}/${id}/${p}/${digest}.jpg`;
}

export async function serveReelCover(env,req,url,at=Date.now()) {
  const match=url.pathname.match(/^\/c\/(\d{10})\/([a-f0-9]{64})\/(ri-[a-f0-9]{64})\/(instagram|youtube|tiktok)\/([a-f0-9]{64})\.jpg$/);
  if(!match || !['GET','HEAD'].includes(req.method))throw new HttpError(404,'Cover unbekannt');
  const [,rawExpiry,sig,id,p,digest]=match;
  const exp=Number(rawExpiry), now=Math.floor(at/1000);
  if(exp<=now || exp>now+TTL)throw new HttpError(410,'Cover-Link abgelaufen');
  const claim=await activeClaim(env,id,p);
  if(!claim || !safeEqual(sig,await hmacHex(env.VF_WEBHOOK_SECRET,coverMessage(id,p,digest,claim.nonce,exp))))
    throw new HttpError(403,'Cover-Link ungültig');
  const object=await env.VIDEOS[req.method==='HEAD'?'head':'get'](reelKey(id));
  if(!object || object.customMetadata?.digest!==digest)throw new HttpError(404,'Cover unbekannt');
  return new Response(req.method==='HEAD'?null:object.body,{headers:{...imageHeaders,'content-length':String(object.size)}});
}

// A derived delivery asset is accessible only for the precise signed cover and
// an active TikTok delivery. The original source is never substituted in storage.
export async function coveredTikTokAsset(env,req,url,at=Date.now()) {
  const match=url.pathname.match(/^\/mt\/(\d{10})\/([a-f0-9]{64})\/(ri-[a-f0-9]{64})\/([a-f0-9]{64})\.mp4$/);
  if(!match || !['HEAD','GET'].includes(req.method))throw new HttpError(404,'Video unbekannt');
  const [,rawExpiry,sig,id,digest]=match;
  const exp=Number(rawExpiry),now=Math.floor(at/1000);
  if(exp<=now || exp>now+21600)throw new HttpError(410,'Video-Link abgelaufen');
  const expected=await hmacHex(env.VF_WEBHOOK_SECRET,`media.tiktok.${id}.${digest}.${exp}`);
  if(!safeEqual(sig,expected))throw new HttpError(403,'Video-Link ungültig');
  const row=await env.DB.prepare("SELECT i.metadata FROM reel_imports i JOIN reel_results r ON r.reel=i.id WHERE i.id=? AND i.state IN ('sending','syncing','reading','result') AND r.platform='tiktok' AND r.state IN ('uploading','queued','pending','sent')").bind(id).first();
  if(!allowsReelCover(row))throw new HttpError(404,'Video unbekannt');
  const cover=await env.VIDEOS.head(reelKey(id));
  if(cover?.customMetadata?.digest!==digest)throw new HttpError(404,'Cover unbekannt');
  const storage_key='reels/tiktok/'+id+'/'+digest+'.mp4';
  const media=await env.VIDEOS.head(storage_key);
  if(!media || media.httpMetadata?.contentType!=='video/mp4' || media.size<65536 || media.size>92000000)throw new HttpError(404,'Video unbekannt');
  return {storage_key,storage_state:'stored',size:media.size};
}
