#!/usr/bin/env python3
"""Safety checks for the public site files. Standard library only.

  python scripts/check_site.py                 run every check against the repo root
  python scripts/check_site.py --strict        a skipped check counts as a failure (used in CI)
  python scripts/check_site.py --stage site    run the checks, then copy ONLY the allowlisted files into ./site

Exit code 0 = every check passed, 1 = at least one failed. Nothing here needs a secret or the network.
"""
import argparse, base64, hashlib, json, os, re, shutil, subprocess, sys, tempfile

# The ONLY files that ever get published. Anything not listed here never leaves the repo.
SITE_FILES = [
    'index.html', 'sw.js', 'manifest.webmanifest',
    'apple-touch-icon.png', 'badge-96.png', 'icon-192.png', 'icon-512.png',
    'icon-maskable-512.png', 'notif-icon-192.png',
]
TEXT_FILES = ['index.html', 'sw.js', 'manifest.webmanifest']
MAX_FILE_BYTES = 5 * 1024 * 1024          # Cloudflare allows 25 MiB per file; 5 MiB here means something is wrong
# Tracked files that must never exist in the repo (private data, local config, secrets)
FORBIDDEN_TRACKED = [
    r'(^|/)tasks(\.local)?\.json$', r'(^|/)history\.json$', r'(^|/)notes\.json$', r'(^|/)default\.local\.json$',
    r'\.local\.(json|sql|txt)$', r'(^|/)push-secrets', r'(^|/)\.env', r'(^|/)backups/', r'(^|/)profile/',
    r'\.(pem|key|p12|pfx)$',
]
SECRET_PATTERNS = [
    (r'service_role', 'the text "service_role"'),
    (r'sb_secret_[A-Za-z0-9_\-]{8,}', 'a Supabase secret key (sb_secret_...)'),
    (r'-----BEGIN [A-Z ]*PRIVATE KEY-----', 'a private key block'),
    (r'(?i)vapid[_-]?private[_-]?key\s*[:=]\s*[\'"]?[A-Za-z0-9_\-]{20,}', 'a VAPID private key'),
    (r'(?i)(api[_-]?token|secret|password)\s*[:=]\s*[\'"][A-Za-z0-9_\-/+=]{24,}[\'"]', 'a long token-like secret assignment'),
    (r'\bcf[a-z]{0,2}_[A-Za-z0-9]{30,}\b', 'something shaped like a Cloudflare API token'),
    (r'\bgh[pousr]_[A-Za-z0-9]{30,}\b', 'a GitHub token'),
]
JWT_RE = re.compile(r'eyJ[A-Za-z0-9_\-]{5,}\.[A-Za-z0-9_\-]{5,}\.[A-Za-z0-9_\-]{5,}')

results = []   # (status, name, detail)  status: PASS / FAIL / SKIP


def record(status, name, detail=''):
    results.append((status, name, detail))


def read_text(root, name):
    with open(os.path.join(root, name), 'rb') as f:
        return f.read().decode('utf-8').replace('\r\n', '\n')


def check_files(root):
    missing = [n for n in SITE_FILES if not os.path.isfile(os.path.join(root, n))]
    record('FAIL' if missing else 'PASS', 'every site file exists', ('missing: ' + ', '.join(missing)) if missing else '%d files' % len(SITE_FILES))
    big = [n for n in SITE_FILES if os.path.isfile(os.path.join(root, n)) and os.path.getsize(os.path.join(root, n)) > MAX_FILE_BYTES]
    record('FAIL' if big else 'PASS', 'no file is unexpectedly large', ('too large: ' + ', '.join(big)) if big else 'all under 5 MiB')
    return not missing


def inline_script(html):
    m = re.search(r'<script>([\s\S]*)</script>', html)   # same rule csp.py uses
    return m.group(1) if m else None


def csp_directives(html):
    tag = re.search(r'<meta[^>]*Content-Security-Policy[^>]*>', html, re.I)
    if not tag:
        return None
    m = re.search(r'content\s*=\s*"([^"]*)"', tag.group(0)) or re.search(r"content\s*=\s*'([^']*)'", tag.group(0))
    if not m:
        return None
    out = {}
    for part in m.group(1).split(';'):
        part = part.strip()
        if part:
            name, *vals = part.split()
            out[name.lower()] = vals
    return out


def check_csp(root):
    html = read_text(root, 'index.html')
    script = inline_script(html)
    if script is None:
        record('FAIL', 'index.html has one inline script', 'no <script>...</script> found')
        return
    n_tags = len(re.findall(r'<script\b', html, re.I))
    n_src = len(re.findall(r'<script\b[^>]*\bsrc\s*=', html, re.I))
    record('PASS' if n_tags == 1 and n_src == 0 else 'FAIL', 'exactly one inline script, no external scripts',
           '%d script tag(s), %d with src' % (n_tags, n_src))
    want = 'sha256-' + base64.b64encode(hashlib.sha256(script.encode('utf-8')).digest()).decode()
    d = csp_directives(html)
    if d is None:
        record('FAIL', 'Content-Security-Policy meta is present', 'not found')
        return
    record('PASS', 'Content-Security-Policy meta is present')
    src = d.get('script-src', [])
    have = [v.strip("'") for v in src]
    record('PASS' if want in have else 'FAIL', 'CSP script hash matches the inline script (run: python csp.py)',
           'expected ' + want + (' but CSP has ' + ', '.join(have) if want not in have else ''))
    bad = [v for v in src if v.strip("'") in ('unsafe-inline', 'unsafe-eval') or v == '*' or v.startswith('http')]
    record('FAIL' if bad else 'PASS', 'script-src is hash-only (no unsafe-inline / unsafe-eval / wildcards)', ', '.join(bad))
    record('PASS' if d.get('default-src') == ["'none'"] else 'FAIL', "default-src is 'none'", ' '.join(d.get('default-src', [])) or 'missing')
    urls = set(re.findall(r'https://[a-z0-9\-]+\.supabase\.co', script))
    connect = ' '.join(d.get('connect-src', []))
    miss = [u for u in urls if u not in connect]
    record('FAIL' if miss or not urls else 'PASS', 'every Supabase address the page uses is allowed by connect-src',
           ('not allowed: ' + ', '.join(miss)) if miss else ('no Supabase address found' if not urls else ', '.join(sorted(urls))))


def run_node_check(path):
    node = shutil.which('node')
    if not node:
        return None
    p = subprocess.run([node, '--check', path], capture_output=True, text=True, timeout=60)
    return p.returncode, (p.stderr or p.stdout).strip()


def check_syntax(root):
    html = read_text(root, 'index.html')
    script = inline_script(html) or ''
    with tempfile.TemporaryDirectory() as td:
        p = os.path.join(td, 'inline.js')
        with open(p, 'w', encoding='utf-8') as f:
            f.write(script)
        r = run_node_check(p)
        if r is None:
            record('SKIP', 'inline script parses (node --check)', 'node not installed')
        else:
            record('PASS' if r[0] == 0 else 'FAIL', 'inline script parses (node --check)', r[1][:300])
    r = run_node_check(os.path.join(root, 'sw.js'))
    if r is None:
        record('SKIP', 'sw.js parses (node --check)', 'node not installed')
    else:
        record('PASS' if r[0] == 0 else 'FAIL', 'sw.js parses (node --check)', r[1][:300])


def check_manifest_and_sw(root):
    try:
        man = json.loads(read_text(root, 'manifest.webmanifest'))
    except Exception as e:
        record('FAIL', 'manifest.webmanifest is valid JSON', str(e))
        return
    record('PASS', 'manifest.webmanifest is valid JSON')
    icons = [i.get('src', '') for i in man.get('icons', [])]
    miss = [i for i in icons if not os.path.isfile(os.path.join(root, i.lstrip('./')))]
    record('FAIL' if miss or not icons else 'PASS', 'every manifest icon exists', ('missing: ' + ', '.join(miss)) if miss else '%d icons' % len(icons))
    ok = man.get('start_url') == './' and man.get('scope') == './'
    record('PASS' if ok else 'FAIL', "manifest start_url and scope are './' (works on any address)", 'start_url=%r scope=%r' % (man.get('start_url'), man.get('scope')))
    sw = read_text(root, 'sw.js')
    m = re.search(r'SHELL\s*=\s*\[([^\]]*)\]', sw)
    if not m:
        record('FAIL', 'sw.js precache list found', 'no SHELL = [...] list')
        return
    names = re.findall(r'[\'"]([^\'"]+)[\'"]', m.group(1))
    miss = [n for n in names if n != './' and not os.path.isfile(os.path.join(root, n.lstrip('./')))]
    record('FAIL' if miss else 'PASS', 'every file sw.js precaches exists', ('missing: ' + ', '.join(miss)) if miss else '%d files' % len(names))
    outside = [n for n in names if n not in SITE_FILES and n != './']
    record('FAIL' if outside else 'PASS', 'sw.js only precaches files that get published', ', '.join(outside))
    # Cloudflare Pages redirects /index.html to /. A service worker must never answer a page load with a redirected response (Chrome shows "site can't be reached"), so sw.js has to rebuild them.
    handles = '.redirected' in sw and 'new Response(' in sw
    record('PASS' if handles else 'FAIL', 'sw.js rebuilds redirected responses (hosts that redirect /index.html)', '' if handles else 'no .redirected handling found; page loads can break after the first visit')


def jwt_role(token):
    try:
        seg = token.split('.')[1]
        seg += '=' * (-len(seg) % 4)
        return json.loads(base64.urlsafe_b64decode(seg)).get('role')
    except Exception:
        return '?'


def check_secrets(root):
    found = []
    roles = {}
    for name in TEXT_FILES:
        text = read_text(root, name)
        for pat, label in SECRET_PATTERNS:
            if re.search(pat, text):
                found.append('%s contains %s' % (name, label))
        for tok in JWT_RE.findall(text):
            roles.setdefault(jwt_role(tok), []).append(name)
    record('FAIL' if found else 'PASS', 'no secret-looking text in the published files', '; '.join(found))
    bad = {r: f for r, f in roles.items() if r != 'anon'}
    record('FAIL' if bad else 'PASS', 'every key embedded in the page is the public "anon" key',
           ('found role(s): ' + ', '.join('%s in %s' % (r, f[0]) for r, f in bad.items())) if bad else
           ('%d key(s), all anon' % sum(len(v) for v in roles.values())))


def check_tracked(root):
    git = shutil.which('git')
    if not git or not os.path.isdir(os.path.join(root, '.git')):
        record('SKIP', 'no private or secret files are tracked by git', 'not a git checkout')
        return
    out = subprocess.run([git, '-C', root, 'ls-files'], capture_output=True, text=True).stdout.splitlines()
    hits = [f for f in out if any(re.search(p, f) for p in FORBIDDEN_TRACKED)]
    record('FAIL' if hits else 'PASS', 'no private or secret files are tracked by git', ', '.join(hits) if hits else '%d tracked files checked' % len(out))


def stage(root, dest):
    if os.path.exists(dest):
        shutil.rmtree(dest)
    os.makedirs(dest)
    for n in SITE_FILES:
        shutil.copy2(os.path.join(root, n), os.path.join(dest, n))
    extra = sorted(set(os.listdir(dest)) - set(SITE_FILES))
    if extra:
        raise SystemExit('staging folder has unexpected files: ' + ', '.join(extra))
    return len(SITE_FILES)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--root', default=os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
    ap.add_argument('--strict', action='store_true', help='a skipped check counts as a failure')
    ap.add_argument('--stage', metavar='DIR', help='after the checks pass, copy only the allowlisted files into DIR')
    a = ap.parse_args()
    root = os.path.abspath(a.root)
    if check_files(root):
        check_csp(root)
        check_syntax(root)
        check_manifest_and_sw(root)
        check_secrets(root)
    check_tracked(root)
    failed = skipped = 0
    for status, name, detail in results:
        if status == 'FAIL':
            failed += 1
        if status == 'SKIP':
            skipped += 1
        print('%-5s %s%s' % (status, name, ('  -> ' + detail) if detail else ''))
    bad = failed + (skipped if a.strict else 0)
    print('\n%d passed, %d failed, %d skipped%s' % (len(results) - failed - skipped, failed, skipped, ' (strict)' if a.strict else ''))
    if bad:
        print('NOT SAFE TO DEPLOY')
        sys.exit(1)
    if a.stage:
        print('staged %d files into %s' % (stage(root, a.stage), a.stage))
    print('SAFE TO DEPLOY')


if __name__ == '__main__':
    main()
