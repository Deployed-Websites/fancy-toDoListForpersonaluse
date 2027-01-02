"""Python copy of the notification engine in index.html (NT-ENGINE). Same rules, used by the tray app.
nt_defaults.json is the single list of default settings; tests check it against the page's copy."""
import json, os, re, math, datetime

HERE = os.path.dirname(os.path.abspath(__file__))
DEF = json.load(open(os.path.join(HERE, "nt_defaults.json"), encoding="utf-8"))
LV = ["crit", "high", "med", "low"]
EM = {"crit": "\U0001F534", "high": "\U0001F7E0", "med": "\U0001F7E1", "low": "\u26AA"}


def mk(ov):
    ov = ov or {}
    return lambda k: ov[k] if k in ov else DEF[k]


def hm(s):
    m = re.match(r"^(\d{1,2}):(\d{2})$", str(s or ""))
    return min(1439, int(m.group(1)) * 60 + int(m.group(2))) if m else 0


def in_win(n, a, b):
    if a == b:
        return True
    return (a <= n < b) if a < b else (n >= a or n < b)


def parts(now, off):
    if off is None:
        d = datetime.datetime.fromtimestamp(now / 1000)
    else:
        d = datetime.datetime.fromtimestamp(now / 1000 + off * 60, datetime.timezone.utc)
    return d.hour, d.minute, d.isoweekday()


def at_ts(now, s, off):
    m = hm(s)
    if off is None:
        d = datetime.datetime.fromtimestamp(now / 1000)
        return datetime.datetime(d.year, d.month, d.day, m // 60, m % 60).timestamp() * 1000
    d = datetime.datetime.fromtimestamp(now / 1000 + off * 60, datetime.timezone.utc)
    return datetime.datetime(d.year, d.month, d.day, m // 60, m % 60, tzinfo=datetime.timezone.utc).timestamp() * 1000 - off * 60000


def cut(s, n):
    s = "" if s is None else str(s)
    n = float(n)
    return s[: int(n) - 1].rstrip() + "\u2026" if n > 0 and len(s) > n else s


def rnd(v):
    return int(math.floor(v + 0.5))


def fmt(i, S, proj):
    L = i["L"]
    nm = S(L + ".name")
    em = EM[L] + " " if S("g.emoji") else ""
    hide = S("g.hideNames")
    if i["kind"] == "one":
        x = i["x"]
        p = proj(x)
        title = em + nm + " task" if hide else em + cut(x["text"], S("g.titleMax"))
        if hide:
            body = "Open the dashboard to see it."
        else:
            prog = 50 if x.get("progress") is None else x.get("progress")
            body = cut((p + " \u00b7 " if S("g.project") and p else "") + "Urgency " + str(rnd(i["v"])) + " \u00b7 " + ("in progress (%s%%)" % prog if x.get("status") == "part" else "to do"), S("g.bodyMax"))
    else:
        n = len(i["items"])
        mi = max(0, int(S("g.maxItems") or 0))
        lt = int(S(L + ".top") or 5)
        top = max(1, min(mi, lt) if mi > 0 else lt)
        title = em + str(n) + " " + ("tasks need attention" if i["kind"] == "burst" else nm + " task" + ("" if n == 1 else "s"))
        if hide:
            body = "Open the dashboard to see them."
        else:
            lines = "\n".join("\u2022 " + cut(z["x"]["text"], S("g.titleMax")) for z in i["items"][:top]) + ("\n+ %d more" % (n - top) if n > top else "")
            body = cut(lines, S("g.bodyMax") * 2)
    return {"tag": ("t%s" % i["x"]["id"]) if i["kind"] == "one" else i["kind"] + "-" + L, "title": title, "body": body, "level": L,
            "sticky": bool(S(L + ".sticky")), "silent": bool(S(L + ".silent")), "ids": i["ids"], "kind": i["kind"], "tab": S("g.clickTab")}


def muted_list(v):
    """Projects hidden on one device: a JSON list (or a list)."""
    if isinstance(v, list):
        return [str(p) for p in v]
    try:
        a = json.loads(v or "[]")
        return [str(p) for p in a] if isinstance(a, list) else []
    except Exception:
        return []


def snapshot(tasks, now, S, cfg, urg, proj, off=None):
    """Everything that needs attention right now as one notification (an empty list if nothing does).
    Ignores quiet hours, gaps and daily limits and changes no state."""
    cfg = cfg or {}
    lv = sorted([{"id": i, "min": float(S(i + ".min"))} for i in LV], key=lambda l: -l["min"])
    rk = {l["id"]: i for i, l in enumerate(lv)}
    lim = rk.get(S("d.min"), len(lv) - 1)
    dmp = muted_list(S("d.mp"))
    tcfg, pcfg = cfg.get("tasks") or {}, cfg.get("proj") or {}
    its = []
    for x in tasks:
        if x.get("deleted") or x.get("status") == "done":
            continue
        tc = tcfg.get(str(x["id"])) or {}
        if tc.get("mute") or (tc.get("until") or 0) > now:
            continue
        if pcfg.get(proj(x)) or proj(x) in dmp:
            continue
        v = urg(x)
        L = next((l["id"] for l in lv if v >= l["min"]), lv[-1]["id"])
        if not S(L + ".on") or rk[L] > lim:
            continue
        its.append({"x": x, "v": v, "L": L})
    if not its:
        return []
    its.sort(key=lambda z: -z["v"])
    t = its[0]
    if len(its) == 1:
        i = {"kind": "one", "L": t["L"], "v": t["v"], "x": t["x"], "ids": [t["x"]["id"]], "top": t["v"]}
    else:
        i = {"kind": "burst", "L": t["L"], "items": its, "ids": [z["x"]["id"] for z in its], "top": t["v"]}
    return [fmt(i, S, proj)]


def repeat_due(tasks, now, st, S, cfg, urg, proj, off=None):
    """'Repeat from now': the same summary every rep.every minutes from rep.start, until stopped or rep.hours passes."""
    cfg = cfg or {}
    if not S("rep.on") or not S("g.on") or now < (cfg.get("stopUntil") or 0):
        return []
    start = float(S("rep.start") or 0)
    ev = max(1.0, float(S("rep.every") or 30)) * 6e4
    hrs = float(S("rep.hours") or 0)
    if hrs > 0 and now > start + hrs * 36e5:
        return []
    if S("rep.quiet") and S("g.quiet"):
        h, mi, _ = parts(now, off)
        if in_win(h * 60 + mi, hm(S("g.qFrom")), hm(S("g.qTo"))):
            return []
    if now < max(float(st.get("rep") or 0), start) + ev:
        return []
    st["rep"] = now
    r = snapshot(tasks, now, S, cfg, urg, proj, off)
    for n in r:
        n["tag"] = "rep"
    return r


def tick(tasks, now, st, S, cfg, urg, proj, off=None):
    return _tick_main(tasks, now, st, S, cfg, urg, proj, off) + repeat_due(tasks, now, st, S, cfg, urg, proj, off)


def _tick_main(tasks, now, st, S, cfg, urg, proj, off=None):
    cfg = cfg or {}
    out = []
    st.setdefault("sent", {})
    st.setdefault("log", [])
    st.setdefault("dig", {})
    st.setdefault("any", 0)
    for k in list(st["sent"].keys()):
        st["sent"][k] = [t for t in st["sent"][k] if now - t < 864e5]
        if not st["sent"][k]:
            del st["sent"][k]
    st["log"] = [t for t in st["log"] if now - t < 864e5]
    if not S("g.on") or now < (cfg.get("stopUntil") or 0):
        return out
    h, mi, wd = parts(now, off)
    nm = h * 60 + mi
    quiet = S("g.quiet") and in_win(nm, hm(S("g.qFrom")), hm(S("g.qTo")))
    lv = sorted([{"id": i, "min": float(S(i + ".min"))} for i in LV], key=lambda l: -l["min"])

    def lv_of(v):
        for l in lv:
            if v >= l["min"]:
                return l["id"]
        return lv[-1]["id"]

    rk = {l["id"]: i for i, l in enumerate(lv)}
    lim = rk.get(S("d.min"), len(lv) - 1)
    dmp = muted_list(S("d.mp"))
    each, dg = [], {}
    tcfg, pcfg = cfg.get("tasks") or {}, cfg.get("proj") or {}
    for x in tasks:
        if x.get("deleted") or x.get("status") == "done":
            continue
        tc = tcfg.get(str(x["id"])) or {}
        if tc.get("mute") or (tc.get("until") or 0) > now:
            continue
        if pcfg.get(proj(x)):
            continue
        if proj(x) in dmp:
            continue
        v = urg(x)
        L = lv_of(v)
        if not S(L + ".on") or rk[L] > lim:
            continue
        if S(L + ".mode") == "digest" and not tc.get("every"):
            dg.setdefault(L, []).append({"x": x, "v": v})
            continue
        arr = st["sent"].get(str(x["id"]), [])
        last = arr[-1] if arr else 0
        every = float(tc.get("every") or S(L + ".every"))
        if not in_win(nm, hm(S(L + ".from")), hm(S(L + ".to"))):
            continue
        if len(arr) >= float(S(L + ".maxDay")):
            continue
        if last and now - last < every * 60000:
            continue
        each.append({"x": x, "v": v, "L": L})
    if quiet:
        keep = []
        for i in each:
            if S(i["L"] + ".quiet") is False:
                keep.append(i)
            elif S("g.qMode") == "drop":
                st["sent"].setdefault(str(i["x"]["id"]), []).append(now)
        each = keep
        for L in LV:
            if S(L + ".quiet") is not False:
                dg.pop(L, None)
    items = []
    each.sort(key=lambda i: -i["v"])
    if float(S("g.burst")) >= 2 and len(each) >= float(S("g.burst")):
        items.append({"kind": "burst", "L": each[0]["L"], "items": each, "ids": [i["x"]["id"] for i in each], "top": each[0]["v"]})
    else:
        for i in each:
            items.append({"kind": "one", "L": i["L"], "v": i["v"], "x": i["x"], "ids": [i["x"]["id"]], "top": i["v"]})
    for L in LV:
        if not dg.get(L):
            continue
        ts = at_ts(now, S(L + ".at"), off)
        days = S(L + ".days")
        day_ok = days == "daily" or (days == "weekdays" and wd <= 5) or (days == "weekly" and wd == int(S(L + ".wd")))
        if not day_ok or now < ts or now - ts > float(S("g.lateH")) * 36e5 or (st["dig"].get(L) or 0) >= ts:
            continue
        its = sorted(dg[L], key=lambda z: -z["v"])
        items.append({"kind": "digest", "L": L, "ts": ts, "items": its, "ids": [z["x"]["id"] for z in its], "top": its[0]["v"]})
    if not items:
        return out
    if st["any"] and now - st["any"] < float(S("g.minGap")) * 60000:
        return out
    room = min(float(S("g.maxHour")) - len([t for t in st["log"] if now - t < 36e5]), float(S("g.maxDay")) - len(st["log"]))
    if room <= 0:
        return out
    items.sort(key=lambda i: -i["top"])
    for i in items[: int(room)]:
        out.append(fmt(i, S, proj))
        if i["kind"] == "digest":
            st["dig"][i["L"]] = i["ts"]
        else:
            for idd in i["ids"]:
                st["sent"].setdefault(str(idd), []).append(now)
        st["log"].append(now)
    st["any"] = now
    if S("g.orderLast"):
        out.reverse()
    return out


# ---- urgency (copy of autoUrg / effUrg in the page) ----
def _flags(f):
    r = 0
    for c in f or "":
        r |= {"i": re.I, "m": re.M, "s": re.S}.get(c, 0)
    return r


def make_helpers(tasks, app_cfg):
    """tasks = live tasks in list order; app_cfg = config.local.json. Returns (urg(x), proj(x))."""
    app_cfg = app_cfg or {}
    rules = []
    for r in app_cfg.get("urgRules", []):
        try:
            rules.append((re.compile(r["re"], _flags(r.get("flags"))), r["v"], r.get("why", "")))
        except Exception:
            pass
    stage = app_cfg.get("urgStage", {})
    prules = []
    for r in app_cfg.get("projectRules", []):
        try:
            prules.append((re.compile(r["re"], _flags(r.get("flags"))), r["name"]))
        except Exception:
            pass
    idx, seen = {}, {}
    for x in tasks:
        g = x.get("group")
        idx[x["id"]] = seen.get(g, 0)
        seen[g] = seen.get(g, 0) + 1

    def urg(x):
        u = x.get("urgency")
        if isinstance(u, (int, float)) and not isinstance(u, bool):
            return u
        v = 50
        hit = next((r for r in rules if r[0].search(x.get("text", ""))), None)
        if hit:
            v = hit[1]
        elif x.get("group") in stage:
            v = stage[x["group"]][0] - min(12, idx.get(x["id"], 0) * 2)
            if re.match(r"^Optional", x.get("text", ""), re.I):
                v -= 25
        if x.get("status") == "part":
            v += 6
        return max(0, min(100, v))

    def proj(x):
        g = x.get("group", "")
        for rx, name in prules:
            if rx.search(g):
                return name
        return g

    return urg, proj
