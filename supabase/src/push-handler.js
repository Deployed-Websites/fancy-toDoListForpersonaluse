/*HANDLER*/
/* Runs on a schedule (pg_cron -> pg_net) and on demand for a signed-in "send a test". Reads tasks and settings with the service role,
   runs the same notification engine as the page, and sends Web Push to each device row. */
const ENV=k=>Deno.env.get(k)||'';
const SBU=()=>ENV('SUPABASE_URL'),SRK=()=>ENV('SUPABASE_SERVICE_ROLE_KEY');
const ORDER=['crit','high','med','low'];
const SITE='https://task-tracker-cxs.pages.dev/';
/* Browsers ask permission (an OPTIONS "preflight") before calling this from the website, so every reply carries CORS headers for the site only */
const ORIGINS=['https://task-tracker-cxs.pages.dev'];
const cors=req=>{const o=(req&&req.headers.get('origin'))||'';return{'Access-Control-Allow-Origin':ORIGINS.includes(o)?o:ORIGINS[0],'Access-Control-Allow-Headers':'authorization, apikey, content-type, x-client-info','Access-Control-Allow-Methods':'POST, OPTIONS','Access-Control-Max-Age':'86400','Vary':'Origin'}};
let CUR=null;
const json=(o,c)=>new Response(JSON.stringify(o),{status:c||200,headers:{'Content-Type':'application/json',...cors(CUR)}});
async function db(path,opt){opt=opt||{};
  const r=await fetch(SBU()+'/rest/v1/'+path,{method:opt.method||'GET',headers:{apikey:SRK(),Authorization:'Bearer '+SRK(),'Content-Type':'application/json',...(opt.headers||{})},body:opt.body?JSON.stringify(opt.body):undefined});
  if(!r.ok)throw new Error(path.split('?')[0]+' '+r.status+' '+(await r.text().catch(()=>'')).slice(0,120));
  const t=await r.text();return t?JSON.parse(t):null}
const same=(a,b)=>{if(!a||!b||a.length!==b.length)return false;let d=0;for(let i=0;i<a.length;i++)d|=a.charCodeAt(i)^b.charCodeAt(i);return d===0};
/* minutes from UTC to the user's wall clock right now, for an IANA zone name (handles daylight saving) */
function tzOff(tz,now){try{const f=new Intl.DateTimeFormat('en-US',{timeZone:tz,hourCycle:'h23',year:'numeric',month:'numeric',day:'numeric',hour:'numeric',minute:'numeric',second:'numeric'}).formatToParts(new Date(now)),g=t=>+f.find(p=>p.type===t).value;
  return Math.round((Date.UTC(g('year'),g('month')-1,g('day'),g('hour'),g('minute'),g('second'))-Math.floor(now/1000)*1000)/6e4)}catch(e){return 0}}
/* copy of the page's autoUrg / projOf, driven by the config stored in app_state.config */
function helpers(tasks,cfg){cfg=cfg||{};const rules=[],stage=cfg.urgStage||{},prules=[];
  (cfg.urgRules||[]).forEach(r=>{try{rules.push([new RegExp(r.re,r.flags||''),r.v])}catch(e){}});
  (cfg.projectRules||[]).forEach(r=>{try{prules.push([new RegExp(r.re,r.flags||''),r.name])}catch(e){}});
  const idx={},seen={};tasks.forEach(x=>{idx[x.id]=seen[x.group]||0;seen[x.group]=idx[x.id]+1});
  const urg=x=>{if(typeof x.urgency==='number')return x.urgency;let v=50;const r=rules.find(a=>a[0].test(x.text));
    if(r)v=r[1];else if(stage[x.group]){v=stage[x.group][0]-Math.min(12,idx[x.id]*2);if(/^Optional/i.test(x.text))v-=25}
    if(x.status==='part')v+=6;return Math.max(0,Math.min(100,v))};
  const proj=x=>{const r=prules.find(a=>a[0].test(x.group));return r?r[1]:x.group};return{urg,proj}}
const payload=n=>JSON.stringify({title:n.title,body:n.body,tag:n.tag,sticky:!!n.sticky,silent:!!n.silent,tab:n.tab||'overview'});
async function deliver(subs,n,res){let delivered=0;
  for(const s of subs){
    try{const r=await WP.send({endpoint:s.endpoint,p256dh:s.p256dh,auth:s.auth},payload(n),{pub:ENV('VAPID_PUBLIC_KEY'),priv:ENV('VAPID_PRIVATE_KEY'),subject:ENV('VAPID_SUBJECT')||SITE,urgency:n.level==='crit'?'high':'normal',ttl:43200});
      if(r.status>=200&&r.status<300){delivered++;res.sent++;res.okIds.add(s.id)}
      else if(r.status===404||r.status===410){res.gone.add(s.id)}
      else{res.failed++;res.errors.push(r.status+' '+r.text)}}
    catch(e){res.failed++;res.errors.push(String(e&&e.message||e).slice(0,100))}}
  return delivered}
async function forUser(uid,subs,now,res,snap){
  const [set,tasksRaw,app,stt]=await Promise.all([db('notif_settings?user_id=eq.'+uid+'&select=ov,cfg,tz&limit=1'),db('tasks?user_id=eq.'+uid+'&select=id,grp,title,status,progress,urgency,deleted&order=id.asc&limit=1000'),db('app_state?user_id=eq.'+uid+'&select=config&limit=1'),db('push_state?user_id=eq.'+uid+'&select=st&limit=1')]);
  const ov={...((set&&set[0]&&set[0].ov)||{})};for(const k of Object.keys(ov))if(/^d\./.test(k))delete ov[k];ov['d.min']='low';
  const cfg=(set&&set[0]&&set[0].cfg)||{},tz=(set&&set[0]&&set[0].tz)||'UTC';
  const tasks=(tasksRaw||[]).filter(x=>!x.deleted).map(x=>({id:x.id,group:x.grp,text:x.title,status:x.status,progress:x.progress,urgency:x.urgency}));
  const h=helpers(tasks,app&&app[0]&&app[0].config),st=(stt&&stt[0]&&stt[0].st)||{};
  const o={tasks,now,st,S:NT.mk(ov),cfg,urg:h.urg,proj:h.proj,off:tzOff(tz,now)},out=snap?NT.snapshot(o):NT.tick(o);
  let attempted=0,delivered=0;
  for(const n of out){const rank=ORDER.indexOf(n.level),targets=subs.filter(s=>ORDER.indexOf(s.min_level||'low')>=rank);
    if(!targets.length)continue;const grp=new Map();for(const s of targets){const m=NT.mutedList(s.muted),k=JSON.stringify([...m].sort());if(!grp.has(k))grp.set(k,{m,subs:[]});grp.get(k).subs.push(s)}
      for(const g of grp.values()){const nn=NT.forDevice(n,g.m,o.S,o);if(!nn)continue;attempted++;delivered+=await deliver(g.subs,nn,res)}}
  res.notifications+=out.length;
  if(!snap&&!(attempted>0&&delivered===0))await db('push_state?on_conflict=user_id',{method:'POST',headers:{Prefer:'resolution=merge-duplicates'},body:{user_id:uid,st,updated:new Date(now).toISOString()}})}
async function run(req){
  const sec=ENV('CRON_SECRET'),hdr=req.headers.get('x-cron-secret')||'';let mode=null,uid=null;
  if(sec&&hdr&&same(sec,hdr))mode='cron';
  else{const a=req.headers.get('authorization')||'';
    if(/^Bearer\s+\S+/i.test(a)){const r=await fetch(SBU()+'/auth/v1/user',{headers:{apikey:ENV('SUPABASE_ANON_KEY')||SRK(),Authorization:a}});if(r.ok){const u=await r.json();if(u&&u.id){uid=u.id;mode='user'}}}}
  if(!mode)return json({error:'unauthorized'},401);
  if(!ENV('VAPID_PUBLIC_KEY')||!ENV('VAPID_PRIVATE_KEY'))return json({error:'VAPID keys are not set as function secrets'},500);
  let body={};try{body=await req.json()}catch(e){}
  const now=Date.now(),res={mode,users:0,notifications:0,sent:0,failed:0,removed:0,errors:[],okIds:new Set(),gone:new Set()};
  let subs=await db('push_subs?select=id,user_id,endpoint,p256dh,auth,min_level,muted'+(mode==='user'?'&user_id=eq.'+uid:''));subs=subs||[];
  const by={};subs.forEach(s=>(by[s.user_id]=by[s.user_id]||[]).push(s));
  if(mode==='user'){
    if(body.action!=='test'&&body.action!=='now')return json({error:'unknown action'},400);
    const mine=by[uid]||[];res.users=1;if(!mine.length)return json({...res,okIds:0,gone:0,error:'no device is registered for push'},200);
    if(body.action==='now')await forUser(uid,mine,now,res,true);else await deliver(mine,{title:'🔔 Test from the server',body:'If you can read this, real push works even with everything closed.',tag:'nt-srv-test',tab:'notif',sticky:false,silent:false,level:'high'},res)}
  else for(const u of Object.keys(by)){res.users++;try{await forUser(u,by[u],now,res)}catch(e){res.failed++;res.errors.push(String(e&&e.message||e).slice(0,140))}}
  if(res.gone.size)await db('push_subs?id=in.('+[...res.gone].join(',')+')',{method:'DELETE'}).catch(()=>{});
  if(res.okIds.size)await db('push_subs?id=in.('+[...res.okIds].join(',')+')',{method:'PATCH',body:{last_ok:new Date(now).toISOString()}}).catch(()=>{});
  res.removed=res.gone.size;const out={...res,okIds:res.okIds.size,gone:res.gone.size,errors:res.errors.slice(0,5)};return json(out)}
Deno.serve(async req=>{CUR=req;if(req.method==='OPTIONS')return new Response(null,{status:204,headers:cors(req)});try{return await run(req)}catch(e){return json({error:String(e&&e.message||e).slice(0,200)},500)}});
/*END-HANDLER*/
