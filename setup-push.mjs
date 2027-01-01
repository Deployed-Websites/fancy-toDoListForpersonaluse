// Run once:  node setup-push.mjs
// Makes your VAPID keys and the schedule secret, saves them ONLY in git-ignored local files, and writes the ready-to-paste SQL.
// It prints the PUBLIC key (safe to share). The private key and the secret are never printed.
import { webcrypto as c } from 'node:crypto';
import fs from 'node:fs';
const here = new URL('.', import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, '$1');
const secretsFile = here + 'push-secrets.local.txt', sqlOut = here + 'supabase-push-setup.local.sql', tpl = here + 'supabase-push-setup.sql';
const b64u = b => Buffer.from(b).toString('base64').replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
let vals = {};
if (fs.existsSync(secretsFile)) {
  for (const l of fs.readFileSync(secretsFile, 'utf8').split(/\r?\n/)) { const m = /^([A-Z_]+)=(.*)$/.exec(l); if (m) vals[m[1]] = m[2]; }
  console.log('Using the keys already saved in push-secrets.local.txt (not making new ones).');
}
if (!vals.VAPID_PUBLIC_KEY || !vals.VAPID_PRIVATE_KEY || !vals.CRON_SECRET) {
  const kp = await c.subtle.generateKey({ name: 'ECDSA', namedCurve: 'P-256' }, true, ['sign', 'verify']);
  const j = await c.subtle.exportKey('jwk', kp.privateKey), x = Buffer.from(j.x, 'base64url'), y = Buffer.from(j.y, 'base64url');
  vals = {
    VAPID_PUBLIC_KEY: b64u(Buffer.concat([Buffer.from([4]), x, y])),
    VAPID_PRIVATE_KEY: j.d,
    VAPID_SUBJECT: 'https://deployed-websites.github.io/fancy-toDoListForpersonaluse/',
    CRON_SECRET: b64u(c.getRandomValues(new Uint8Array(32)))
  };
  fs.writeFileSync(secretsFile, '# PRIVATE. Never commit or share this file. Paste these four into Supabase -> Edge Functions -> Secrets.\n' + Object.entries(vals).map(([k, v]) => k + '=' + v).join('\n') + '\n');
}
fs.writeFileSync(sqlOut, fs.readFileSync(tpl, 'utf8').replaceAll('__CRON_SECRET__', vals.CRON_SECRET));
console.log('\nDone.\n  1. Private values are in push-secrets.local.txt (git-ignored).\n  2. Ready-to-paste SQL is in supabase-push-setup.local.sql (git-ignored).\n\nYour PUBLIC key (safe to share, paste it to Claude):\n' + vals.VAPID_PUBLIC_KEY + '\n');
