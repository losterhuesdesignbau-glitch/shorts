import { HttpError, json, nowIso, unb64url } from './util.js';
import { buildMetadata } from './metadata.js';
import { getSettings, takenSlots } from './core.js';
import { accessToken } from './oauth.js';
import { dispatchGithub } from './github.js';
import { issueReelCoverPath, reelCoverIsAttached } from './covers.js';
import { nextFreeSlot, normalizeSlots, formatLocal } from './schedule.js';

const dest = ['instagram','tiktok','youtube'];
const recoveryId='ri-db6771525a20c8a143eccaa80b230e7ffae41777952917565131494dac50bd5b';
const tiltRetryId='ri-06165792b3c6d2ebfaea79f6edf6b7f0d52cfee1a67f18da854d046c0fb9956a';
const tiltRetrySha='8ca7ac8d347eb864a4fcc091babb21023f9e0e3f3bd1a5d1c8e417baae51a453';
const tilt34RetryId='ri-030934b69376de7fc8361028e1bad8173dbdb5db49b7fb905680ced97a5ce26f';
const tilt34RetrySha='aa75532d0bf23f2f9b33b4637515775feb5864f559e2689e47a95a6c57254e90';
export function scopedRecovery(r,platform) {
  if (r.id===recoveryId && ['tiktok','instagram'].includes(platform)) return 'aA2440rr6zE';
  if (r.id===tilt34RetryId && r.sha===tilt34RetrySha && platform==='instagram') return '0Sk5X4soHLo';
  if (r.id===tiltRetryId && r.sha===tiltRetrySha && platform==='instagram') return 'iiX9iToEbus';
  return null;
}
const retrying=r=>{
  const target=r.problem?.match(/^retry-(tiktok|instagram)$/)?.[1];
  return scopedRecovery(r,target) ? target : null;
};
const hash = /^[a-f0-9]{64}$/;
const must = (ok, msg='Zustand geändert. Bitte neu laden.', code=409) => {
  if (!ok) throw new HttpError(code, msg);
};
const stmt = (e, sql, ...args) => e.DB.prepare(sql).bind(...args);
const one = (e, ...args) => stmt(e,...args).first();
const all = async (e, ...args) => (await stmt(e,...args).all()).results;
const find = (e,id) => one(e,'SELECT * FROM reel_imports WHERE id=?',id);
const results = (e,id) => all(e,'SELECT platform,state,remote,link,updated FROM reel_results WHERE reel=? ORDER BY platform',id);
const limit = e => Math.min(92000000, Math.max(0, Math.trunc(Number(e.REEL_MAX_BYTES ?? 92000000)) || 0));
const deliveryProfile = (duration,frames) => (duration===60 && frames===1440) || (duration===61 && frames===3660) || (duration===14 && frames===420) || (duration===15 && frames===450);
const age = row => Date.now() - Date.parse(row.updated);
const choices = s => normalizeSlots(s.slots).filter(t => dest.every(p => {
  const ps = s.platform_slots?.[p];
  return !ps?.length || normalizeSlots(ps).includes(t);
}));

async function policy(e,r) {
  const s = await getSettings(e);
  must(s.engine2_paused === false && dest.every(p => s.platforms_enabled[p] === true), 'Engine 2 oder Plattform pausiert');
  must(s.youtube_privacy === 'public' && s.tiktok_privacy === 'PUBLIC_TO_EVERYONE' &&
       ['auto','direct'].includes(s.tiktok_mode), 'Öffentlicher Modus gesperrt');
  must(choices(s).length, 'Kein gemeinsamer Termin');
  must(r.size <= limit(e), 'Upload-Limit geändert');
  must(!await one(e,'SELECT id FROM videos WHERE id=? OR sha256 IN (?,?) LIMIT 1',r.id,r.sha,r.id.slice(3)), 'Bereits in ViralFlow');
  if (r.slot) {
    must(choices(s).includes(formatLocal(r.slot,s.timezone).slice(-5)), 'Termin geändert');
    must(!await one(e,"SELECT id FROM publications WHERE scheduled_at=? AND status NOT IN ('failed','cancelled')",r.slot),'Termin belegt');
  }
  if (r.targets) {
    const targets = JSON.parse(r.targets);
    for (const p of ['instagram','youtube']) {
      const conn = await one(e,'SELECT account_id FROM connections WHERE platform=?',p);
      must(conn?.account_id === targets[p].id,'Verbindung geändert');
    }
  }
  return s;
}

async function ingest(e,req) {
  let m;
  try { m = JSON.parse(new TextDecoder().decode(unb64url(req.headers.get('x-reel') || ''))); }
  catch { throw new HttpError(400,'Manifest fehlt'); }
  must(m?.version===1 && typeof m.sha==='string' && typeof m.source==='string' && hash.test(m.sha) && hash.test(m.source) && m.source!==m.sha &&
    typeof m.script==='string' && m.script.trim().length>=12 && m.script.length<=1600 &&
    deliveryProfile(m.duration,m.frames) &&
    (m.duration===60 ? m.series===undefined : (m.duration===61 ? m.series==='miitown-games' : (m.duration===14 || m.duration===15) && m.series==='dirt2gloss') &&
      typeof m.title==='string' && (m.series==='dirt2gloss' ? /^[A-Za-z0-9][A-Za-z0-9 .:&!?'-]{0,59}$/ : /^[A-Za-z0-9][A-Za-z0-9 .&!?'-]{0,59}$/).test(m.title)) &&
    req.headers.get('content-type')==='video/mp4' &&
    !req.headers.has('content-encoding'), 'Ungültige Lieferung',400);
  must(m.size===Number(req.headers.get('content-length')) && m.size>=65536 && m.size<=limit(e),'Dateigröße ungültig',413);
  const id='ri-'+m.source, key='reels/'+m.sha+'.mp4';
  const previous = await one(e,'SELECT id,sha FROM reel_imports WHERE id=? OR sha=?',id,m.sha);
  if (previous) {
    must(previous.id===id && previous.sha===m.sha,'Andere Fassung vorhanden');
    return json({id,duplicate:true});
  }
  // R2 verifies SHA-256 during streaming. Never buffer a full video in the isolate.
  const object = await e.VIDEOS.put(key,req.body,{sha256:m.sha,httpMetadata:{contentType:'video/mp4'}});
  must(object?.size===m.size,'Prüfsumme oder Länge falsch',422);
  const prefix = (m.script.match(/^.{1,78}?[?!.](?=\s|$)/)?.[0] || 'Reality Repair');
  const mii = m.series==='miitown-games';
  const car = m.series==='dirt2gloss';
  const md = buildMetadata({script:m.script,settings:await getSettings(e),meta:{
    language:'en', title:mii ? m.title + ' | MiiTown Games' : prefix + ' | Reality Repair', description:m.script.split(/(?<=[.!?])\s+/).slice(1,4).join(' ')+' AI-generated short with synthetic narration.',
    hashtags:mii ? ['MiiTownGames','AnimatedChallenge','AIGenerated'] : ['RealityRepair','AIGenerated',...(/dryer/i.test(m.script)?['NightLaundry','Dryer','Shadows']:['ShortFilm'])]}});
  if(car) {
    // The supplied caption contains the required attributions and links. Keep it
    // intact on every platform; never derive a shortened caption from it.
    const title=m.title+' | DIRT2GLOSS';
    const caption=m.script.trim()+'\n\nAI-generated 3D animation. #AIGenerated';
    const tags=[...new Set([...caption.matchAll(/#([a-zA-Z0-9_]+)/g)].map(x=>x[1].toLowerCase()))];
    Object.assign(md,{title,description:caption,hashtags:tags});
    Object.assign(md.youtube,{title:title+' #Shorts',description:caption,tags});
    md.instagram.caption=caption;
    md.tiktok.title=caption;
  } else md.instagram.caption=md.instagram.caption.split(/\s+#/)[0]+'\n\n'+md.hashtags.slice(0,5).map(t=>'#'+t).join(' ');
  await stmt(e,"INSERT OR IGNORE INTO reel_imports(id,sha,size,storage_key,metadata,state,updated) VALUES(?,?,?,?,?,'private',?)",
    id,m.sha,m.size,key,JSON.stringify(md),nowIso()).run();
  must((await find(e,id))?.sha===m.sha);
  return json({id});
}

async function dispatch(e,r,mode,immediate=false) {
  const nonce = crypto.randomUUID();
  const phase = immediate ? 'immediate' : {check:'checking',send:'starting',sync:'syncing'}[mode];
  // The slot and the right to dispatch move together. Cron, cancel and repeat clicks
  // compete for the same scheduled row and only a single transition can succeed.
  const change = immediate
    ? await stmt(e,"UPDATE reel_imports SET state=?,nonce=?,updated=?,problem=NULL,slot=NULL WHERE id=? AND state='scheduled' AND updated=? AND slot=? AND sha=? AND targets=? AND (SELECT COUNT(*) FROM reel_results WHERE reel=? AND state='reserved' AND remote IS NULL)=3",
        phase,nonce,nowIso(),r.id,r.updated,r.slot,r.sha,r.targets,r.id).run()
    : await stmt(e,'UPDATE reel_imports SET state=?,nonce=?,updated=?,problem=NULL WHERE id=? AND state=? AND updated=?',
        phase,nonce,nowIso(),r.id,r.state,r.updated).run();
  must(change.meta.changes===1);
  try { await dispatchGithub(e,'vf-reel',{id:r.id,mode,nonce}); }
  catch {
    // No re-dispatch when acknowledgement is lost. Invalidate only an unclaimed intent.
    await stmt(e,"UPDATE reel_imports SET state=?,nonce=NULL,problem='dispatch',updated=? WHERE id=? AND state=? AND nonce=?",
      mode==='sync'?'result':'blocked',nowIso(),r.id,phase,nonce).run();
    throw new HttpError(503,'Dispatch unbestätigt. Status prüfen.');
  }
}

// Diagnostic only for the existing Night Laundry delivery. Authenticated dashboard,
// never dispatches, exposes no tokens and returns no unrelated media or caption text.
async function nightLaundryDiagnosis(e,r) {
  const account=JSON.parse(r.targets)?.instagram?.id;
  if(account!=='17841432202896108' || r.sha!=='6f6df8e1d4758c16f980e4e7a5ec3456c4156408c9e5ca2e3585b0809f94a352')
    throw new HttpError(404,'Unbekannter Import');
  const out={mediaReady:false,instagram:'unconfirmed'};
  try {
    const file=await transfer(e,r.id);
    const object=file?.storage_state==='stored' && await e.VIDEOS.get(file.storage_key,{range:{offset:0,length:64}});
    if(object) {
      const prefix=new Uint8Array(await object.arrayBuffer());
      out.mediaReady=object.size===r.size && prefix.length===64 &&
        new TextDecoder().decode(prefix.slice(4,8))==='ftyp';
    }
  } catch { /* diagnostic never publishes */ }
  try {
    out.instagramStage='connection';
    const tok=await accessToken(e,'instagram');
    if(tok.graph_base!=='https://graph.facebook.com' || tok.account_id!==account) {
      out.instagram='connection_changed';
      return out;
    }
    // Compare the provider's configured API version with the disclosure version.
    // Read only; never follow redirects carrying an authorization header.
    const versions=[...new Set(['v27.0',tok.graph_version])].filter(v=>/^v[0-9]{2}\.0$/.test(v));
    const checks=await Promise.all(versions.map(async v=>{
      try {
        const response=await fetch('https://graph.facebook.com/'+v+'/'+account+'/media?limit=50&fields=id,permalink,media_product_type,caption,timestamp',
          {headers:{Authorization:'Bearer '+tok.access_token},redirect:'manual',signal:AbortSignal.timeout(8000)});
        const payload=await response.json().catch(()=>({}));
        const code=payload.error?.code;
        return {v,status:response.status,code:Number.isInteger(code)?code:undefined,rows:response.ok && Array.isArray(payload.data)?payload:null};
      } catch(err) {
        return {v,status:0,kind:['TimeoutError','AbortError','TypeError'].includes(err?.name)?err.name:'transport'};
      }
    }));
    out.instagramStage='meta_media';
    out.instagramChecks=checks.map(({rows,...status})=>status);
    const body=checks.find(x=>x.rows)?.rows;
    if(!body) return out;
    if(!Array.isArray(body.data)) return out;
    const rows=body.data;
    const title=r.metadata && JSON.parse(r.metadata).title.split(' | ')[0];
    const matches=rows.filter(x=>x.media_product_type==='REELS' && typeof x.caption==='string' && x.caption.includes(title) && /#nightlaundry/i.test(x.caption));
    out.instagram=matches.length?'published':(!body.paging?.next || rows.some(x=>x.timestamp?.slice(0,16)<'2026-12-15T21:15'))?'no_match':'incomplete';
    const link=matches[0]?.permalink?.split('?')[0];
    if(link && links.instagram.test(link)) out.link=link;
  } catch (err) { if(err instanceof HttpError) out.instagramHttp=err.status; }
  return out;
}

// Only an authenticated dashboard request can create an approval.
export async function reelDashboard(e,req,path) {
  if(req.method==='GET' && path==='/api/reels') {
    return json({limit:limit(e),items:await all(e,'SELECT id,state,updated,metadata FROM reel_imports ORDER BY updated DESC LIMIT 30')});
  }
  if(req.method==='POST') {
    must(req.headers.get('origin')===new URL(req.url).origin,'Herkunft ungültig',403);
    if(path==='/api/reels') {
      try { return await ingest(e,req); }
      catch(err) { if(err instanceof HttpError) throw err; throw new HttpError(422,'Datei oder Prüfsumme nicht angenommen'); }
    }
  }
  const match=path.match(/^\/api\/reels\/(ri-[a-f0-9]{64})(?:\/(check|approve|sync|cancel|now|retry-tiktok|retry-instagram))?$/);
  must(match,'Unbekannter Import',404);
  const [,id,action]=match, r=await find(e,id);
  must(r,'Unbekannter Import',404);
  if(!action && req.method==='GET') {
    if(new URL(req.url).searchParams.get('probe')==='night-laundry') return json(await nightLaundryDiagnosis(e,r));
    const {state,sha,size,updated,slot,problem}=r;
    return json({id,state,sha,size,updated,slot,problem,metadata:JSON.parse(r.metadata),targets:JSON.parse(r.targets),results:await results(e,id),cover:await reelCoverIsAttached(e,id)});
  }
  must(action && req.method==='POST','Methode',405);
  const body=await req.json().catch(()=>({}));
  must(body.sha===r.sha && body.updated===r.updated);
  if(action==='check') {
    must(['private','blocked','ready'].includes(r.state));
    const old=await results(e,id);
    must(old.every(d=>d.state==='reserved'));
    if(old.length) await stmt(e,"DELETE FROM reel_results WHERE reel=? AND state='reserved' AND EXISTS(SELECT 1 FROM reel_imports WHERE id=? AND state='blocked')",id,id).run();
    await dispatch(e,r,'check');
  } else if(action==='approve') {
    must(r.state==='ready' && age(r)<1800000 && r.targets && body.intent==='PUBLIC_ALL_THREE' &&
      JSON.stringify(body.targets)===r.targets && body.id===id,'Freigabe fehlt oder ist abgelaufen');
    if(/ \| (MiiTown Games|DIRT2GLOSS)$/.test(JSON.parse(r.metadata).title))
      must(await reelCoverIsAttached(e,id),'Bitte zuerst ein passendes Cover für dieses Reel speichern');
    const s=await policy(e,r);
    const slot=nextFreeSlot({slots:choices(s),tz:s.timezone,taken:await takenSlots(e)});
    const batch=await e.DB.batch([
      stmt(e,"UPDATE OR IGNORE reel_imports SET state='scheduled',slot=?,updated=? WHERE id=? AND state='ready' AND updated=? AND NOT EXISTS (SELECT 1 FROM publications WHERE scheduled_at=? AND status NOT IN ('failed','cancelled'))",slot,nowIso(),id,r.updated,slot),
      ...dest.map(p=>stmt(e,"INSERT OR IGNORE INTO reel_results SELECT id,?,'reserved',NULL,NULL,? FROM reel_imports WHERE id=? AND state='scheduled' AND slot=?",p,nowIso(),id,slot))
    ]);
    must(batch[0].meta.changes===1);
    return json({slot});
  } else if(action==='now') {
    must(r.state==='scheduled' && r.slot && r.targets && body.intent==='SEND_APPROVED_NOW' &&
      body.id===id && body.slot===r.slot && JSON.stringify(body.targets)===r.targets);
    const rows=await results(e,id);
    must(rows.length===3 && dest.every(p=>rows.some(x=>x.platform===p && x.state==='reserved' && !x.remote)));
    await policy(e,r);
    await dispatch(e,r,'send',true);
  } else if(action==='retry-tiktok' || action==='retry-instagram') {
    const platform=action.slice(6);
    const youtubeReceipt=scopedRecovery(r,platform);
    must(youtubeReceipt && r.state==='result' && body.intent==='RETRY_ONE_PLATFORM' && body.id===id &&
      JSON.stringify(body.targets)===r.targets,'Keine Freigabe für diesen Einzel-Neuversuch');
    if (r.id===tilt34RetryId && platform==='instagram') must(await reelCoverIsAttached(e,id),'Für Tilt Room 3.4 bitte zuerst das Cover speichern');
    const rows=await results(e,id);
    must(rows.some(x=>x.platform===platform && x.state==='unknown' && !x.remote) &&
      rows.some(x=>x.platform==='youtube' && x.state==='public' && x.remote===youtubeReceipt));
    await policy(e,r);
    const nonce=crypto.randomUUID();
    const st=await stmt(e,"UPDATE reel_imports SET state='immediate',slot=NULL,nonce=?,problem=?,updated=? WHERE id=? AND state='result' AND updated=? AND nonce IS NULL AND EXISTS (SELECT 1 FROM reel_results WHERE reel=? AND platform=? AND state='unknown' AND remote IS NULL)",
                         nonce,action,nowIso(),id,r.updated,id,platform).run();
    must(st.meta.changes===1);
    try { await dispatchGithub(e,'vf-reel',{id,mode:'send',nonce}); }
    catch {
      await stmt(e,"UPDATE reel_imports SET state='result',nonce=NULL,problem='dispatch',updated=? WHERE id=? AND state='immediate' AND nonce=?",nowIso(),id,nonce).run();
      throw new HttpError(503,'Neuversuch nicht bestätigt. Status prüfen.');
    }
  } else if(action==='cancel') {
    must(r.state==='scheduled');
    const batch=await e.DB.batch([
      stmt(e,"UPDATE reel_imports SET state='private',slot=NULL,targets=NULL,updated=? WHERE id=? AND state='scheduled' AND updated=?",nowIso(),id,r.updated),
      stmt(e,"DELETE FROM reel_results WHERE reel=? AND state='reserved' AND EXISTS(SELECT 1 FROM reel_imports WHERE id=? AND state='private')",id,id)
    ]);
    must(batch[0].meta.changes===1);
  } else {
    must(r.state==='result' && (await results(e,id)).some(x=>x.remote && ['pending','queued','sent'].includes(x.state)));
    await dispatch(e,r,'sync');
  }
  return json({ok:true});
}

export async function reelCron(e) {
  // Fenced timeouts. Never repeat an upload. Checking and syncing have no publish permission.
  const expiry=nowIso(new Date(Date.now()-45*60000));
  await stmt(e,"UPDATE reel_imports SET nonce=NULL,state=CASE WHEN state IN ('sending','syncing','reading') THEN 'result' ELSE 'blocked' END,problem='timeout',updated=? WHERE updated<? AND state IN ('checking','validating','starting','immediate','sending','syncing','reading')",nowIso(),expiry).run();
  const rows=await all(e,"SELECT * FROM reel_imports WHERE state='scheduled' AND slot<=? ORDER BY slot LIMIT 3",nowIso());
  for(const r of rows) {
    try {
      await policy(e,r);
      must(Date.now()-Date.parse(r.slot)<15*60000);
      await dispatch(e,r,'send');
    } catch {
      await stmt(e,"UPDATE reel_imports SET state='blocked',problem='policy',updated=? WHERE id=? AND state='scheduled' AND updated=?",nowIso(),r.id,r.updated).run();
    }
  }
}

export async function transfer(e,id) {
  return one(e,"SELECT storage_key, 'stored' AS storage_state FROM reel_imports WHERE id=? AND state IN ('sending','syncing','reading','result') AND EXISTS (SELECT 1 FROM reel_results WHERE reel=? AND platform IN ('tiktok','instagram') AND state IN ('uploading','queued','pending','sent','unknown'))",id,id);
}

const links = {
  youtube:/^https:\/\/youtube\.com\/shorts\/[\w-]+$/,
  instagram:/^https:\/\/(?:www\.)?instagram\.com\/(?:reel|p)\/[\w-]+\/?$/,
  tiktok:/^https:\/\/(?:www\.)?tiktok\.com\/@[\w.]+\/video\/\d+\/?$/,
};

export async function reelEngine(e,method,path,d) {
  const m=path.match(/^\/api\/engine\/reels\/(ri-[a-f0-9]{64})\/(begin|verified|fail|claim|report|finish)$/);
  must(m && method==='POST','Unbekannter Auftrag',404);
  const [,id,op]=m, r=await find(e,id);
  must(r && r.nonce && r.nonce===d.nonce && age(r)<45*60000);
  const update=async (sql,...args)=>{
    const res=await stmt(e,'UPDATE reel_imports SET '+sql+' WHERE id=? AND nonce=? AND state=?',
      ...args,id,r.nonce,r.state).run();
    must(res.meta.changes===1);
    return json({ok:true});
  };
  if(op==='begin') {
    const mode={checking:'check',starting:'send',immediate:'send',syncing:'sync'}[r.state];
    must(mode && mode===d.mode);
    if(mode==='send') {
      const due=r.state==='immediate' && r.slot===null ? Date.parse(r.updated) : Date.parse(r.slot);
      must(r.targets && due<=Date.now() && Date.now()-due<30*60000);
      await policy(e,r);
    }
    await update('state=?,updated=?',{check:'validating',send:'sending',sync:'reading'}[mode],nowIso());
    return json({id,sha:r.sha,size:r.size,key:r.storage_key,metadata:JSON.parse(r.metadata),
      targets:JSON.parse(r.targets),results:await results(e,id),limit:limit(e),retry:mode==='send' && retrying(r)});
  }
  if(op==='fail') {
    must(['validating','sending','reading','starting','immediate','syncing','checking'].includes(r.state));
    const started=await one(e,"SELECT reel FROM reel_results WHERE reel=? AND state<>'reserved'",id);
    const problem=['file','youtube','instagram','tiktok','policy','receipt'].includes(d.problem)?d.problem:'runner';
    return update('nonce=NULL,state=?,problem=?,updated=?',started?'result':'blocked',problem,nowIso());
  }
  if(op==='verified') {
    must(r.state==='validating' && d.sha===r.sha && d.size===r.size && deliveryProfile(d.duration,d.frames));
    const targets={};
    for(const p of dest) {
      const t=d.targets?.[p];
      must(t && typeof t.id==='string' && /^[\w.-]{1,128}$/.test(t.id) && typeof t.name==='string' && t.name.length>0 && t.name.length<=180);
      targets[p]={id:t.id,name:t.name};
      if(p==='instagram' && t.channel) {
        must(/^[\w.-]{1,128}$/.test(t.channel));
        targets[p].channel=t.channel;
      }
    }
    const target=JSON.stringify(targets);
    await policy(e,{...r,targets:target,slot:null});
    return update("state='ready',targets=?,nonce=NULL,updated=?,slot=NULL",target,nowIso());
  }
  must(['sending','reading'].includes(r.state));
  if(op==='finish') return update("state='result',nonce=NULL,updated=?",nowIso());
  const p=d.platform;
  must(dest.includes(p));
  if(op==='claim') {
    must(r.state==='sending' && r.sha===d.sha && JSON.parse(r.targets)[p].id===d.target);
    await policy(e,r);
    if(retrying(r)) must(p===retrying(r));
    const res=await stmt(e,"UPDATE reel_results SET state='uploading',updated=? WHERE reel=? AND platform=? AND state=? AND remote IS NULL AND EXISTS (SELECT 1 FROM reel_imports WHERE id=? AND nonce=? AND state='sending')",nowIso(),id,p,retrying(r)?'unknown':'reserved',id,r.nonce).run();
    must(res.meta.changes===1);
    const cover_path=await issueReelCoverPath(e,id,p,r.nonce);
    return json(cover_path?{ok:true,cover_path}:{ok:true});
  }
  if(r.state==='sending' && retrying(r)) must(p===retrying(r));
  const {state,remote=null,link=null}=d;
  must(['unknown','failed','pending','queued','sent','nonpublic','public'].includes(state));
  must((remote && /^[\w:.-]{1,150}$/.test(remote)) || (!remote && ['unknown','failed'].includes(state)));
  must((!link || links[p].test(link)) && (state!=='public' || (remote && link)));
  if(p!=='youtube') must(state!=='public'); // A permalink alone cannot prove visibility.
  if(state==='public') must(link==='https://youtube.com/shorts/'+remote);
  const res=await stmt(e,"UPDATE reel_results SET state=?,remote=?,link=?,updated=? WHERE reel=? AND platform=? AND (state='uploading' OR (state IN ('pending','queued','sent') AND remote=?)) AND EXISTS (SELECT 1 FROM reel_imports WHERE id=? AND nonce=? AND state=?)",
    r.state==='sending' && retrying(r) && state==='unknown'?'retry_unknown':state,remote,link,nowIso(),id,p,remote,id,r.nonce,r.state).run();
  must(res.meta.changes===1);
  return json({ok:true});
}
