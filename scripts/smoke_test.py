#!/usr/bin/env python3
"""Smoke test for a deployed copy of the site. Standard library only.

  python scripts/smoke_test.py https://verify.myproject.pages.dev --site site

Fetches the address and confirms that (1) the files served are the ones that were just staged,
(2) the service worker / manifest / icons are served correctly, and (3) no private file is reachable.
Retries for a while because a fresh deployment can take a minute to appear. Exit 1 on any failure.
"""
import argparse, base64, hashlib, json, os, re, sys, time, urllib.error, urllib.request

ICONS = ['icon-192.png', 'icon-512.png', 'icon-maskable-512.png', 'apple-touch-icon.png', 'notif-icon-192.png', 'badge-96.png']
PRIVATE_PATHS = ['/tasks.local.json', '/tasks.json', '/history.json', '/notes.json', '/config.local.json',
                 '/push-secrets.local.txt', '/server.py', '/.env', '/.git/config', '/supabase-infra-tasks.local.sql']


def get(url, timeout=20):
    req = urllib.request.Request(url, headers={'User-Agent': 'site-smoke-test', 'Cache-Control': 'no-cache'})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.headers.get('Content-Type', ''), r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.headers.get('Content-Type', '') if e.headers else '', e.read()
    except Exception as e:                      # network error, DNS not ready yet, etc.
        return 0, '', str(e).encode()


def local(site, name):
    with open(os.path.join(site, name), 'rb') as f:
        return f.read()


def script_hash(html_bytes):
    m = re.search(r'<script>([\s\S]*)</script>', html_bytes.decode('utf-8').replace('\r\n', '\n'))
    return 'sha256-' + base64.b64encode(hashlib.sha256(m.group(1).encode('utf-8')).digest()).decode() if m else None


def run_checks(base, site):
    problems = []
    want_index = local(site, 'index.html')
    want_hash = script_hash(want_index)
    st, ct, body = get(base + '/')
    if st != 200:
        return ['/ returned HTTP %s (%s)' % (st, body[:80].decode('utf-8', 'replace'))]
    if 'text/html' not in ct:
        problems.append('/ content-type is %r, expected html' % ct)
    if script_hash(body) != want_hash:
        problems.append('the page served is NOT the build that was just staged (script hash differs: still the old version, or altered)')
    if ("'" + want_hash + "'") not in body.decode('utf-8', 'replace'):
        problems.append('served page does not carry the expected CSP hash')
    st, ct, body = get(base + '/sw.js')
    if st != 200 or 'javascript' not in ct:
        problems.append('/sw.js: HTTP %s, content-type %r' % (st, ct))
    elif body.replace(b'\r\n', b'\n') != local(site, 'sw.js').replace(b'\r\n', b'\n'):
        problems.append('/sw.js differs from the staged file')
    st, ct, body = get(base + '/manifest.webmanifest')
    try:
        ok = st == 200 and isinstance(json.loads(body), dict)
    except Exception:
        ok = False
    if not ok:
        problems.append('/manifest.webmanifest: HTTP %s, not valid JSON' % st)
    for n in ICONS:
        st, ct, body = get(base + '/' + n)
        if st != 200 or 'image/png' not in ct or body[:8] != b'\x89PNG\r\n\x1a\n':
            problems.append('/%s: HTTP %s, content-type %r (not a PNG)' % (n, st, ct))
    for p in PRIVATE_PATHS:
        st, ct, body = get(base + p)
        if st == 200 and body.replace(b'\r\n', b'\n') != want_index.replace(b'\r\n', b'\n'):
            problems.append('PRIVATE PATH REACHABLE: %s returned 200 with content that is not the normal page' % p)
        elif st == 200 and 'json' in ct:
            problems.append('PRIVATE PATH REACHABLE: %s returned JSON' % p)
    return problems


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('url')
    ap.add_argument('--site', default='site', help='folder holding the staged files that were deployed')
    ap.add_argument('--tries', type=int, default=8)
    ap.add_argument('--wait', type=int, default=10, help='seconds between tries')
    a = ap.parse_args()
    base = a.url.rstrip('/')
    if not (base.startswith('https://') or base.startswith('http://127.0.0.1') or base.startswith('http://localhost')):
        sys.exit('refusing to test a non-HTTPS address: ' + base)
    problems = []
    for i in range(1, a.tries + 1):
        problems = run_checks(base, a.site)
        if not problems:
            print('smoke test PASSED for %s (attempt %d)' % (base, i))
            return
        print('attempt %d/%d: %d problem(s), e.g. %s' % (i, a.tries, len(problems), problems[0]))
        if i < a.tries:
            time.sleep(a.wait)
    print('\nsmoke test FAILED for %s:' % base)
    for p in problems:
        print('  - ' + p)
    sys.exit(1)


if __name__ == '__main__':
    main()
