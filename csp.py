"""Pins the page's one inline script in its Content-Security-Policy.

Run after ANY edit to the <script> in index.html:   python csp.py
The policy lets the page run only that exact script (by SHA-256), talk only to itself and the
Supabase project, and load nothing else, so injected or third-party script cannot run or phone home.
"""
import base64,hashlib,os,re,sys
H=os.path.dirname(os.path.abspath(__file__));P=os.path.join(H,"index.html")
SUPABASE="https://vtivmamvsjmpqritbfzw.supabase.co"

def policy(digest):
    return ("default-src 'none'; script-src 'sha256-%s'; style-src 'unsafe-inline'; img-src 'self' data: blob:; worker-src 'self'; manifest-src 'self'; "
            "connect-src 'self' %s; base-uri 'none'; form-action 'none'; frame-ancestors 'none'" % (digest,SUPABASE))

def main():
    s=open(P,encoding="utf-8",newline="").read().replace("\r\n","\n")
    m=re.search(r"<script>([\s\S]*)</script>",s)
    if not m:sys.exit("no inline <script> found")
    digest=base64.b64encode(hashlib.sha256(m.group(1).encode("utf-8")).digest()).decode()
    tag='<meta http-equiv="Content-Security-Policy" content="%s">'%policy(digest)
    if 'http-equiv="Content-Security-Policy"' in s:
        s=re.sub(r'<meta http-equiv="Content-Security-Policy"[^>]*>',lambda _:tag,s,count=1)
    else:
        s=s.replace('<meta charset="utf-8">','<meta charset="utf-8">'+tag,1)
    open(P,"w",encoding="utf-8",newline="\n").write(s)
    print("CSP pinned, script sha256-"+digest)

if __name__=="__main__":main()
