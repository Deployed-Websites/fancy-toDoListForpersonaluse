/* Service worker: shows notifications and opens the dashboard when one is clicked. It never caches the page, so the site and its security hash always load fresh. */
self.addEventListener('install',()=>self.skipWaiting());
self.addEventListener('activate',e=>e.waitUntil(self.clients.claim()));
self.addEventListener('fetch',()=>{});
self.addEventListener('push',e=>{
  let d={};try{d=e.data?e.data.json():{}}catch(x){d={title:'Task Dashboard',body:e.data&&e.data.text?e.data.text():''}}
  e.waitUntil(self.registration.showNotification(d.title||'Task Dashboard',{body:d.body||'',tag:d.tag||undefined,renotify:!!d.tag,requireInteraction:!!d.sticky,silent:!!d.silent,icon:'notif-icon-192.png',badge:'badge-96.png',data:{tab:d.tab||'overview'}}))});
self.addEventListener('notificationclick',e=>{
  e.notification.close();const tab=(e.notification.data&&e.notification.data.tab)||'overview',base=self.registration.scope;
  e.waitUntil((async()=>{const all=await self.clients.matchAll({type:'window',includeUncontrolled:true});
    for(const c of all){if(c.url.startsWith(base)){try{await c.focus();c.postMessage({type:'open-tab',tab});return}catch(x){}}}
    await self.clients.openWindow(base+'#tab='+encodeURIComponent(tab))})())});
