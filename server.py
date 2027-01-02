import json,os,time,shutil,threading,http.server,socketserver
H=os.path.dirname(os.path.abspath(__file__));SEED=os.path.join(H,"tasks.json");F=os.path.join(H,"tasks.local.json");HF=os.path.join(H,"history.json");NF=os.path.join(H,"notes.json");BD=os.path.join(H,"backups");DF=os.path.join(H,"default.local.json");CF=os.path.join(H,"config.local.json");NOF=os.path.join(H,"notif.local.json");on_test=None;on_now=None;L=threading.Lock();RETAIN=7*86400  # deleted tasks are removed for good after 7 days
def _load(p,d):
    try:
        with open(p,encoding="utf-8") as f:return json.load(f)
    except Exception:return d
def _save(p,o):  # atomic: write temp, then replace, so a crash never leaves a half-written file
    tmp=p+".tmp"
    with open(tmp,"w",encoding="utf-8") as f:json.dump(o,f,indent=1,ensure_ascii=False)
    os.replace(tmp,p)
def _wt(x):return 1 if x["status"]=="done" else (x.get("progress",50)/100 if x["status"]=="part" else 0)
def _live(t):return [x for x in t if not x.get("deleted")]
def _now():return time.strftime("%Y-%m-%dT%H:%M:%S")
def _ts(s):
    try:return time.mktime(time.strptime(str(s)[:19],"%Y-%m-%dT%H:%M:%S"))
    except Exception:return time.time()
def _purge(t):return [x for x in t if not (x.get("deleted") and time.time()-_ts(x.get("dts"))>RETAIN)]
def _pct(t):
    t=_live(t);return round(sum(_wt(x) for x in t)/len(t)*100,1) if t else 0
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
        t=_live(t)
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
            if s.path.startswith("/api/tasks"):
                t=_load(F,[]);p=_purge(t)
                if len(p)!=len(t):_save(F,p)
                return s._j(p)
            if s.path.startswith("/api/default"):return s._j(_load(DF,{}))
            if s.path.startswith("/api/config"):return s._j(_load(CF,{}))   # personal project text lives here, not in the public page
            if s.path.startswith("/api/history"):return s._j(_load(HF,[]))
            if s.path.startswith("/api/notif"):return s._j(_load(NOF,{}))   # notification settings from the Notifications tab
            if s.path.startswith("/api/notes"):return s._j(_load(NF,{}))
            if s.path.startswith("/api/backups"):return s._j(_backups())
        s._send(open(os.path.join(H,"index.html"),"rb").read().replace(b"\r\n",b"\n"),"text/html; charset=utf-8")
    def do_POST(s):
        d=json.loads(s.rfile.read(int(s.headers["Content-Length"])))
        if s.path.startswith("/api/report"):  # PDF / Word with charts + diagrams
            import report
            fmt="docx" if "fmt=docx" in s.path else "pdf"
            try:b=report.docx_bytes(d) if fmt=="docx" else report.pdf_bytes(d)
            except Exception as e:return s._j({"error":str(e)},500)
            return s._send(b,"application/vnd.openxmlformats-officedocument.wordprocessingml.document" if fmt=="docx" else "application/pdf")
        with L:
            if s.path.startswith("/api/notif/now"):
                cb=on_now
                if cb:threading.Thread(target=cb,daemon=True).start()
                return s._j({"ok":1 if cb else 0})
            if s.path.startswith("/api/notif/test"):
                cb=on_test
                if cb:threading.Thread(target=cb,daemon=True).start()
                return s._j({"ok":1 if cb else 0})
            if s.path.startswith("/api/notif"):
                if not isinstance(d.get("ov"),dict) or not isinstance(d.get("cfg"),dict) or len(json.dumps(d))>200000:return s._j({"ok":0},400)
                _save(NOF,{"ov":d["ov"],"cfg":d["cfg"]});return s._j({"ok":1})
            if s.path.startswith("/api/notes"):
                n=_load(NF,{})
                if d.get("text","").strip():n[d["key"]]=d["text"]
                else:n.pop(d["key"],None)
                _save(NF,n);return s._j({"ok":1})
            if s.path.startswith("/api/restore"):
                name=os.path.basename(d["name"]);p=os.path.join(BD,name)
                if not (name.startswith("tasks-") and os.path.exists(p)):return s._j({"ok":0},404)
                _backup(force=True);shutil.copy2(p,F);t=_load(F,[]);_log(t,{"id":None,"text":"Restored backup "+name,"group":"","from":None,"to":None});return s._j({"ok":1})
            t=_purge(_load(F,[]))
            if s.path.startswith("/api/add"):
                x={"id":max([y["id"] for y in t]+[-1])+1,"group":(d.get("group") or "").strip() or "Inbox","text":d["text"].strip(),"status":"todo","progress":0}
                if not x["text"]:return s._j({"ok":0},400)
                _backup();idx=max([i for i,y in enumerate(t) if y["group"]==x["group"]]+[len(t)-1])+1;t.insert(idx,x)
                _save(F,t);_log(t,{"id":x["id"],"text":x["text"],"group":x["group"],"from":None,"to":"todo","pfrom":None,"pto":0,"kind":"add"});return s._j(x)
            if s.path.startswith(("/api/delete","/api/undelete","/api/purge")):  # soft delete with a way back
                kind=s.path.split("/")[2].split("?")[0];x=next((y for y in t if y["id"]==d["id"]),None)
                if not x:return s._j({"ok":0},404)
                _backup(force=True);st=x["status"]
                if kind=="delete":x["deleted"]=True;x["dts"]=_now()
                elif kind=="undelete":x.pop("deleted",None);x.pop("dts",None)
                else:t.remove(x)
                _save(F,t);_log(t,{"id":x["id"],"text":x["text"],"group":x["group"],"from":None,"to":None,"kind":kind,"prev":st});return s._j({"ok":1})
            if s.path.startswith("/api/default"):  # set / revert / swap (undo+redo) the default list
                cur=_load(DF,{});act=d.get("action")
                if act=="set":
                    prev={k:cur[k] for k in ("ts","tasks") if k in cur} or None
                    _save(DF,{"ts":_now(),"tasks":_live(t),"prev":prev})
                elif act=="undo":  # swaps current and previous, so undoing twice is a redo
                    prev=cur.get("prev") or {}
                    if not cur.get("tasks") and not prev:return s._j({"ok":0},400)
                    _save(DF,{**prev,"prev":{k:cur[k] for k in ("ts","tasks") if k in cur}})
                elif act=="revert":
                    if not cur.get("tasks"):return s._j({"ok":0},400)
                    _backup(force=True);snap={x["id"]:x for x in cur["tasks"]};out=[];seen=set();evs=[]
                    def _pg(x):return x.get("progress",100 if x["status"]=="done" else 50 if x["status"]=="part" else 0)
                    def _ev(x,**k):return dict({"id":x["id"],"text":x["text"],"group":x["group"]},**k)
                    for x in t:
                        seen.add(x["id"]);y=snap.get(x["id"])
                        if y:
                            if x.get("deleted"):evs.append(_ev(y,**{"from":None,"to":None,"kind":"undelete","prev":x["status"]}))
                            elif x["status"]!=y["status"] or _pg(x)!=_pg(y):evs.append(_ev(y,**{"from":x["status"],"to":y["status"],"pfrom":_pg(x),"pto":_pg(y),"kind":"revert"}))
                            out.append(dict(y))
                        else:
                            if not x.get("deleted"):
                                evs.append(_ev(x,**{"from":None,"to":None,"kind":"delete","prev":x["status"]}));x["deleted"]=True;x["dts"]=_now()
                            out.append(x)
                    for i,y in snap.items():
                        if i not in seen:out.append(dict(y));evs.append(_ev(y,**{"from":None,"to":y["status"],"pfrom":None,"pto":_pg(y),"kind":"add"}))
                    _save(F,out)
                    for e in evs:_log(out,e)
                    _log(out,{"id":None,"text":"Reverted to the default list","group":"","from":None,"to":None})
                else:return s._j({"ok":0},400)
                return s._j({"ok":1})
            if s.path.startswith("/api/urgency"):
                for x in t:
                    if x["id"]==d["id"]:
                        _backup()
                        if d.get("value") is None:x.pop("urgency",None)
                        else:x["urgency"]=round(max(0,min(100,float(d["value"]))),1)
                        _save(F,t)
                return s._j({"ok":1})
            if s.path.startswith("/api/bulk"):  # delete / restore / purge many tasks at once (a whole section or project): one restore point, one save, one history entry
                act=d.get("action");ids={i for i in (d.get("ids") or [])[:5000] if isinstance(i,int)}
                if act not in ("delete","undelete","purge") or not ids:return s._j({"ok":0},400)
                hit=[x for x in t if x["id"] in ids and (act!="delete" or not x.get("deleted")) and (act!="undelete" or x.get("deleted"))]
                if not hit:return s._j({"ok":1,"n":0})
                _backup(force=True)
                for x in hit:
                    if act=="delete":x["deleted"]=True;x["dts"]=_now()
                    elif act=="undelete":x.pop("deleted",None);x.pop("dts",None)
                    else:t.remove(x)
                lab=str(d.get("label") or "tasks")[:120];verb={"delete":"Deleted","undelete":"Restored","purge":"Deleted forever"}[act]
                _save(F,t);_log(t,{"id":None,"text":f"{verb} {lab} ({len(hit)} task{'s' if len(hit)!=1 else ''})","group":"","from":None,"to":None,"kind":"bulk","ids":[x["id"] for x in hit]});return s._j({"ok":1,"n":len(hit)})
            if s.path.startswith("/api/import"):  # bulk add / update from a file: one restore point, one save, one history entry
                ST=("todo","part","done")
                def _pr(v):
                    try:return max(0,min(100,int(round(float(v)))))
                    except (TypeError,ValueError):return None
                def _ur(v):
                    try:return None if v is None or v=="" else round(max(0,min(100,float(v))),1)
                    except (TypeError,ValueError):return None
                _backup(force=True);nid=max([y["id"] for y in t]+[-1]);made=0;changed=0;by={x["id"]:x for x in t}
                for a in (d.get("adds") or [])[:2000]:
                    txt=str(a.get("text","")).strip()[:300];g=str(a.get("group","")).strip()[:80]
                    if not txt or not g:continue
                    st=a.get("status") if a.get("status") in ST else "todo";q=_pr(a.get("progress"))
                    nid+=1;x={"id":nid,"group":g,"text":txt,"status":st,"progress":100 if st=="done" else 0 if st=="todo" else max(1,min(99,50 if q is None else q))}
                    u=_ur(a.get("urgency"))
                    if u is not None:x["urgency"]=u
                    t.insert(max([i for i,y in enumerate(t) if y["group"]==g]+[len(t)-1])+1,x);made+=1
                for c in (d.get("updates") or [])[:2000]:
                    x=by.get(c.get("id"))
                    if not x or x.get("deleted"):continue
                    st=c.get("status") if c.get("status") in ST else x["status"];q=_pr(c.get("progress"));old=x.get("progress",100 if x["status"]=="done" else 50 if x["status"]=="part" else 0)
                    pg=100 if st=="done" else 0 if st=="todo" else max(1,min(99,x.get("progress",50) if q is None else q));ch=False
                    if x["status"]!=st or old!=pg:x["status"]=st;x["progress"]=pg;ch=True
                    u=_ur(c.get("urgency"))
                    if u is not None and x.get("urgency")!=u:x["urgency"]=u;ch=True
                    changed+=1 if ch else 0
                _save(F,t);_log(t,{"id":None,"text":f"Imported {made} new task(s), updated {changed}","group":"","from":None,"to":None,"kind":"import"});return s._j({"ok":1,"added":made,"updated":changed})
            if s.path.startswith("/api/batch"):  # revert several tasks at once (one backup, each change logged)
                _backup(force=True);by={x["id"]:x for x in t}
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
