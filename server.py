import json,os,time,shutil,threading,http.server,socketserver
H=os.path.dirname(os.path.abspath(__file__));SEED=os.path.join(H,"tasks.json");F=os.path.join(H,"tasks.local.json");HF=os.path.join(H,"history.json");NF=os.path.join(H,"notes.json");BD=os.path.join(H,"backups");L=threading.Lock()
def _load(p,d):
    try:
        with open(p,encoding="utf-8") as f:return json.load(f)
    except Exception:return d
def _save(p,o):  # atomic: write temp, then replace, so a crash never leaves a half-written file
    tmp=p+".tmp"
    with open(tmp,"w",encoding="utf-8") as f:json.dump(o,f,indent=1,ensure_ascii=False)
    os.replace(tmp,p)
def _wt(x):return 1 if x["status"]=="done" else (x.get("progress",50)/100 if x["status"]=="part" else 0)
def _pct(t):return round(sum(_wt(x) for x in t)/len(t)*100,1) if t else 0
def _backup(force=False):  # snapshot of the state BEFORE a change (at most one per 10s unless forced)
    if not os.path.exists(F):return
    os.makedirs(BD,exist_ok=True);names=sorted(os.listdir(BD))
    if names and not force:
        try:
            if time.time()-os.path.getmtime(os.path.join(BD,names[-1]))<10:return
        except OSError:pass
    shutil.copy2(F,os.path.join(BD,time.strftime("tasks-%Y%m%d-%H%M%S-")+f"{int(time.time()*1000)%1000:03d}.json"))
    for n in sorted(os.listdir(BD))[:-60]:os.remove(os.path.join(BD,n))
def _backups():
    out=[]
    if not os.path.isdir(BD):return out
    for n in sorted(os.listdir(BD),reverse=True)[:30]:
        t=_load(os.path.join(BD,n),None)
        if t is None:continue
        ts=n[6:21]
        out.append({"name":n,"t":f"{ts[:4]}-{ts[4:6]}-{ts[6:8]}T{ts[9:11]}:{ts[11:13]}:{ts[13:15]}","pct":_pct(t),"done":sum(x["status"]=="done" for x in t),"part":sum(x["status"]=="part" for x in t),"total":len(t)})
    return out
def _log(t,ev):
    h=_load(HF,[]);now=time.strftime("%Y-%m-%dT%H:%M:%S");ev.update(t=now,pct=_pct(t))
    if ev.get("kind")=="progress" and h:  # merge quick slider adjustments into one entry
        l=h[-1]
        if l.get("kind")=="progress" and l.get("id")==ev["id"] and time.mktime(time.strptime(now,"%Y-%m-%dT%H:%M:%S"))-time.mktime(time.strptime(l["t"],"%Y-%m-%dT%H:%M:%S"))<120:
            l.update(to=ev["to"],pto=ev["pto"],t=now,pct=ev["pct"]);_save(HF,h);return
    h.append(ev);_save(HF,h[-2000:])
def _apply(t,x,ns,np_,kind):
    old=x["status"];op=x.get("progress",100 if old=="done" else 50 if old=="part" else 0)
    if old==ns and op==np_:return False
    _backup();x["status"]=ns;x["progress"]=np_;_save(F,t)
    _log(t,{"id":x["id"],"text":x["text"],"group":x["group"],"from":old,"to":ns,"pfrom":op,"pto":np_,"kind":kind});return True
class Q(http.server.BaseHTTPRequestHandler):
    def log_message(s,*a):pass
    def _send(s,b,ct,c=200,extra=None):
        s.send_response(c);s.send_header("Content-Type",ct);s.send_header("Cache-Control","no-store");s.send_header("Content-Length",str(len(b)))
        for k,v in (extra or {}).items():s.send_header(k,v)
        s.end_headers();s.wfile.write(b)
    def _j(s,o,c=200):s._send(json.dumps(o).encode(),"application/json",c)
    def do_GET(s):
        with L:
            if s.path.startswith("/api/tasks"):return s._j(_load(F,[]))
            if s.path.startswith("/api/history"):return s._j(_load(HF,[]))
            if s.path.startswith("/api/notes"):return s._j(_load(NF,{}))
            if s.path.startswith("/api/backups"):return s._j(_backups())
        s._send(open(os.path.join(H,"index.html"),"rb").read(),"text/html; charset=utf-8")
    def do_POST(s):
        d=json.loads(s.rfile.read(int(s.headers["Content-Length"])))
        if s.path.startswith("/api/report"):  # PDF / Word with charts + diagrams
            import report
            fmt="docx" if "fmt=docx" in s.path else "pdf"
            try:b=report.docx_bytes(d) if fmt=="docx" else report.pdf_bytes(d)
            except Exception as e:return s._j({"error":str(e)},500)
            return s._send(b,"application/vnd.openxmlformats-officedocument.wordprocessingml.document" if fmt=="docx" else "application/pdf")
        with L:
            if s.path.startswith("/api/notes"):
                n=_load(NF,{})
                if d.get("text","").strip():n[d["key"]]=d["text"]
                else:n.pop(d["key"],None)
                _save(NF,n);return s._j({"ok":1})
            if s.path.startswith("/api/restore"):
                name=os.path.basename(d["name"]);p=os.path.join(BD,name)
                if not (name.startswith("tasks-") and os.path.exists(p)):return s._j({"ok":0},404)
                _backup(force=True);shutil.copy2(p,F);t=_load(F,[]);_log(t,{"id":None,"text":"Restored backup "+name,"group":"","from":None,"to":None});return s._j({"ok":1})
            t=_load(F,[])
            if s.path.startswith("/api/add"):
                x={"id":max([y["id"] for y in t]+[-1])+1,"group":d["group"],"text":d["text"].strip(),"status":"todo","progress":0}
                if not x["text"]:return s._j({"ok":0},400)
                _backup();idx=max([i for i,y in enumerate(t) if y["group"]==x["group"]]+[len(t)-1])+1;t.insert(idx,x)
                _save(F,t);_log(t,{"id":x["id"],"text":x["text"],"group":x["group"],"from":None,"to":"todo","pfrom":None,"pto":0,"kind":"add"});return s._j(x)
            if s.path.startswith("/api/urgency"):
                for x in t:
                    if x["id"]==d["id"]:
                        _backup()
                        if d.get("value") is None:x.pop("urgency",None)
                        else:x["urgency"]=round(max(0,min(100,float(d["value"]))),1)
                        _save(F,t)
                return s._j({"ok":1})
            if s.path.startswith("/api/batch"):  # revert several tasks at once (one backup, each change logged)
                by={x["id"]:x for x in t}
                for c in d["changes"]:
                    x=by.get(c["id"])
                    if x:
                        ns=c["status"];p=100 if ns=="done" else 0 if ns=="todo" else max(1,min(99,int(c.get("progress",50))))
                        _apply(t,x,ns,p,"revert")
                return s._j({"ok":1})
            for x in t:
                if x["id"]==d["id"]:
                    if s.path.startswith("/api/progress"):
                        p=max(0,min(100,int(d["progress"])));_apply(t,x,"todo" if p==0 else "done" if p>=100 else "part",p,"progress")
                    else:
                        ns=d["status"];p=100 if ns=="done" else 0 if ns=="todo" else max(1,min(99,int(d.get("progress",50))))
                        _apply(t,x,ns,p,"status")
        s._j({"ok":1})
class S(socketserver.ThreadingMixIn,http.server.HTTPServer):daemon_threads=True;allow_reuse_address=True
def make(port=8765):
    if not os.path.exists(F) and os.path.exists(SEED):shutil.copyfile(SEED,F)  # local copy; edits here never touch the repo's tasks.json
    if not os.path.exists(HF):
        with L:
            t=_load(F,[]);_save(HF,[{"t":time.strftime("%Y-%m-%dT%H:%M:%S"),"pct":_pct(t),"id":None,"text":"Dashboard started","group":"","from":None,"to":None}])
    return S(("127.0.0.1",port),Q)
