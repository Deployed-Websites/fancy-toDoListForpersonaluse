/*WEBPUSH*/
/* Web Push without dependencies: RFC 8291 (aes128gcm message encryption) and RFC 8292 (VAPID), using only WebCrypto and fetch. */
const WP=(()=>{
const te=new TextEncoder();
const b64u=b=>{const a=new Uint8Array(b);let s='';for(let i=0;i<a.length;i++)s+=String.fromCharCode(a[i]);return btoa(s).replace(/\+/g,'-').replace(/\//g,'_').replace(/=+$/,'')};
const unb64u=s=>{s=String(s).replace(/-/g,'+').replace(/_/g,'/');while(s.length%4)s+='=';const b=atob(s),a=new Uint8Array(b.length);for(let i=0;i<b.length;i++)a[i]=b.charCodeAt(i);return a};
const cat=(...a)=>{const o=new Uint8Array(a.reduce((n,x)=>n+x.length,0));let p=0;for(const x of a){o.set(x,p);p+=x.length}return o};
async function hkdf(salt,ikm,info,len){const k=await crypto.subtle.importKey('raw',ikm,'HKDF',false,['deriveBits']);return new Uint8Array(await crypto.subtle.deriveBits({name:'HKDF',hash:'SHA-256',salt,info},k,len*8))}
/* o.salt / o.asPriv ({d,x,y} base64url) are only for tests with the RFC's fixed values; normally both are random */
async function encrypt(plain,uaPub,auth,o){o=o||{};
  const salt=o.salt||crypto.getRandomValues(new Uint8Array(16));let priv,pub;
  if(o.asPriv){priv=await crypto.subtle.importKey('jwk',{kty:'EC',crv:'P-256',d:o.asPriv.d,x:o.asPriv.x,y:o.asPriv.y,ext:true},{name:'ECDH',namedCurve:'P-256'},false,['deriveBits']);pub=cat(new Uint8Array([4]),unb64u(o.asPriv.x),unb64u(o.asPriv.y))}
  else{const kp=await crypto.subtle.generateKey({name:'ECDH',namedCurve:'P-256'},true,['deriveBits']);priv=kp.privateKey;pub=new Uint8Array(await crypto.subtle.exportKey('raw',kp.publicKey))}
  const ua=await crypto.subtle.importKey('raw',uaPub,{name:'ECDH',namedCurve:'P-256'},false,[]);
  const secret=new Uint8Array(await crypto.subtle.deriveBits({name:'ECDH',public:ua},priv,256));
  const ikm=await hkdf(auth,secret,cat(te.encode('WebPush: info\0'),uaPub,pub),32);
  const cek=await hkdf(salt,ikm,te.encode('Content-Encoding: aes128gcm\0'),16),nonce=await hkdf(salt,ikm,te.encode('Content-Encoding: nonce\0'),12);
  const key=await crypto.subtle.importKey('raw',cek,'AES-GCM',false,['encrypt']);
  const ct=new Uint8Array(await crypto.subtle.encrypt({name:'AES-GCM',iv:nonce},key,cat(plain,new Uint8Array([2]))));   // one record; 0x02 marks the last record
  const header=cat(salt,new Uint8Array([0,0,16,0]),new Uint8Array([pub.length]),pub);                                   // rs = 4096
  return{body:cat(header,ct),dbg:{secret,ikm,cek,nonce,header}}}
async function vapid(endpoint,subject,pubB64,privB64,exp){
  const head=b64u(te.encode(JSON.stringify({typ:'JWT',alg:'ES256'}))),claims=b64u(te.encode(JSON.stringify({aud:new URL(endpoint).origin,exp:exp||Math.floor(Date.now()/1000)+12*3600,sub:subject})));
  const pub=unb64u(pubB64),key=await crypto.subtle.importKey('jwk',{kty:'EC',crv:'P-256',d:privB64,x:b64u(pub.slice(1,33)),y:b64u(pub.slice(33,65)),ext:true},{name:'ECDSA',namedCurve:'P-256'},false,['sign']);
  const sig=new Uint8Array(await crypto.subtle.sign({name:'ECDSA',hash:'SHA-256'},key,te.encode(head+'.'+claims)));
  return'vapid t='+head+'.'+claims+'.'+b64u(sig)+', k='+pubB64}
/* sub = {endpoint,p256dh,auth}; cfg = {pub,priv,subject,ttl,urgency} */
async function send(sub,text,c){c=c||{};const pl=te.encode(text);if(pl.length>3800)throw new Error('payload too large');
  const e=await encrypt(pl,unb64u(sub.p256dh),unb64u(sub.auth)),a=await vapid(sub.endpoint,c.subject,c.pub,c.priv);
  const r=await fetch(sub.endpoint,{method:'POST',headers:{'Content-Encoding':'aes128gcm','Content-Type':'application/octet-stream',TTL:String(c.ttl||43200),Urgency:c.urgency||'normal',Authorization:a},body:e.body});
  return{status:r.status,text:r.status>=300?(await r.text().catch(()=>'')).slice(0,120):''}}
return{b64u,unb64u,cat,encrypt,vapid,send}
})();
/*END-WEBPUSH*/
