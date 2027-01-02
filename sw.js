/* Service worker: shows notifications, opens the dashboard when one is clicked, and keeps a copy of the page so the app still opens with no connection.
   The page is always fetched from the network first (3 s limit), so you get new versions as soon as you are online and the page and its security hash stay a matching pair.
   Only when the network fails or is too slow does the saved copy open. Data never goes through here: requests to the database are not touched. Not used by the local tray server (port 8765). */
const CACHE='td-shell-v2',SCOPE=self.registration.scope,INDEX=new URL('index.html',SCOPE).href;
const SHELL=['index.html','manifest.webmanifest','icon-192.png','icon-512.png','icon-maskable-512.png','apple-touch-icon.png','notif-icon-192.png','badge-96.png'].map(f=>new URL(f,SCOPE).href);
const TRAY=()=>location.port==='8765';
/* Some hosts (Cloudflare Pages) redirect /index.html to /. A page load must never be answered with a redirected response (Chrome shows "site can't be reached"), so rebuild it as a plain one. */
const clean=async r=>{if(!r.redirected)return r;const b=await r.blob();return new Response(b,{status:r.status,statusText:r.statusText,headers:r.headers})};
self.addEventListener('install',e=>e.waitUntil((async()=>{
  if(!TRAY()){const c=await caches.open(CACHE);await Promise.all(SHELL.map(async u=>{try{const r=await fetch(u,{cache:'no-store'});if(r.ok)await c.put(u,await clean(r))}catch(x){}}))}
  self.skipWaiting()})()));
self.addEventListener('activate',e=>e.waitUntil((async()=>{for(const k of await caches.keys())if(k!==CACHE)await caches.delete(k);await self.clients.claim()})()));
self.addEventListener('fetch',e=>{const r=e.request,u=new URL(r.url);
  if(r.method!=='GET'||u.origin!==location.origin||TRAY())return;
  const nav=r.mode==='navigate',key=nav?INDEX:u.href;
  if(!nav&&!SHELL.includes(u.href))return;
  e.respondWith((async()=>{const c=await caches.open(CACHE);
    try{const ctl=new AbortController(),t=setTimeout(()=>ctl.abort(),3000);
      const res=await clean(await fetch(key,{signal:ctl.signal,cache:'no-store'}));clearTimeout(t);
      if(res.ok)c.put(key,res.clone());return res}
    catch(x){const hit=await c.match(key);if(hit)return clean(hit);throw x}})())});
self.addEventListener('push',e=>{
  let d={};try{d=e.data?e.data.json():{}}catch(x){d={title:'Task Dashboard',body:e.data&&e.data.text?e.data.text():''}}
  e.waitUntil(self.registration.showNotification(d.title||'Task Dashboard',{body:d.body||'',tag:d.tag||undefined,renotify:!!d.tag,requireInteraction:!!d.sticky,silent:!!d.silent,icon:'notif-icon-192.png',badge:'badge-96.png',data:{tab:d.tab||'overview'}}))});
self.addEventListener('notificationclick',e=>{
  e.notification.close();const tab=(e.notification.data&&e.notification.data.tab)||'overview',base=self.registration.scope;
  e.waitUntil((async()=>{const all=await self.clients.matchAll({type:'window',includeUncontrolled:true});
    for(const c of all){if(c.url.startsWith(base)){try{await c.focus();c.postMessage({type:'open-tab',tab});return}catch(x){}}}
    await self.clients.openWindow(base+'#tab='+encodeURIComponent(tab))})())});
