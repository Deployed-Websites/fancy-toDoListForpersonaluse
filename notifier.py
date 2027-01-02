"""Windows toasts for the local list. Runs inside the tray app and follows the settings saved from the Notifications tab."""
import os, json, time, threading
import nt_engine as E

H = os.path.dirname(os.path.abspath(__file__))
TASKS, CONF, SETS, STATE = (os.path.join(H, n) for n in ("tasks.local.json", "config.local.json", "notif.local.json", "notif-state.local.json"))
ICON = os.path.join(H, "icon-192.png")


def _load(p, d):
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return d


def _save(p, o):
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(o, f)
    os.replace(tmp, p)


def toast(n, url, fallback=None):
    try:
        from winotify import Notification, audio
        link = url + "#tab=" + str(n.get("tab") or "overview")
        t = Notification(app_id="Task Dashboard", title=n["title"][:120], msg=(n["body"] or " ")[:300], icon=ICON if os.path.exists(ICON) else "", duration="long" if n.get("sticky") else "short", launch=link)
        t.set_audio(audio.Silent if n.get("silent") else audio.Default, loop=False)
        t.add_actions(label="Open dashboard", launch=link)
        t.show()
        return True
    except Exception:
        if fallback:
            try:
                fallback(n["body"] or " ", n["title"])
                return True
            except Exception:
                pass
    return False


class Notifier:
    def __init__(self, url, fallback=None):
        self.url, self.fallback, self.stop_, self.last = url, fallback, False, 0

    def settings(self):
        s = _load(SETS, {})
        return s.get("ov") or {}, s.get("cfg") or {}

    def tick_once(self, now=None):
        now = now or time.time() * 1000
        ov, cfg = self.settings()
        S = E.mk(ov)
        tasks = [x for x in _load(TASKS, []) if not x.get("deleted")]
        urg, proj = E.make_helpers(tasks, _load(CONF, {}))
        st = _load(STATE, {})
        out = E.tick(tasks, now, st, S, cfg, urg, proj, None)
        _save(STATE, st)
        for i, n in enumerate(out):
            if i:
                time.sleep(0.8)
            toast(n, self.url, self.fallback)
        return out

    def show_now(self, now=None):
        """Show what needs attention right now, ignoring quiet hours and limits. Changes no saved state."""
        now = now or time.time() * 1000
        ov, cfg = self.settings()
        S = E.mk(ov)
        tasks = [x for x in _load(TASKS, []) if not x.get("deleted")]
        urg, proj = E.make_helpers(tasks, _load(CONF, {}))
        out = E.snapshot(tasks, now, S, cfg, urg, proj, None)
        if not out:
            out = [{"title": "Nothing needs attention", "body": "Everything is done, muted or snoozed right now.", "sticky": False, "silent": True, "tab": S("g.clickTab")}]
        for n in out:
            n["tag"] = "now"
            toast(n, self.url, self.fallback)
        return out

    def test(self):
        ov, _ = self.settings()
        S = E.mk(ov)
        toast({"title": "\U0001F534 Test: a Critical task", "body": "This is how a notification looks with your settings. Click it to open the dashboard.", "sticky": False, "silent": False, "tab": S("g.clickTab")}, self.url, self.fallback)

    def loop(self):
        while not self.stop_:
            try:
                ov, _ = self.settings()
                every = max(1, float(E.mk(ov)("g.tick"))) * 60
                if time.time() - self.last >= every - 1:
                    self.last = time.time()
                    self.tick_once()
            except Exception:
                pass
            time.sleep(15)

    def start(self):
        threading.Thread(target=self.loop, daemon=True).start()
