import os,sys,time,shutil,threading,subprocess,webbrowser,pystray
from PIL import Image,ImageDraw
import server
import notifier
HERE=os.path.dirname(os.path.abspath(__file__));PORT=8765;URL=f"http://127.0.0.1:{PORT}"
AUTO="--autostart" in sys.argv;DELAY=90
srv=None;win=None;quitting=[False];nfy=notifier.Notifier(URL)
def pull(i=None,m=None):
    """Fast-forward this folder to GitHub (so edits saved from the deployed site do not leave us behind). Never merges or overwrites."""
    if not os.path.isdir(os.path.join(HERE,".git")):return "no git repo"
    try:
        r=subprocess.run(["git","-C",HERE,"pull","--ff-only"],capture_output=True,text=True,timeout=40,creationflags=0x08000000)
        msg=(r.stdout+r.stderr).strip().splitlines()[-1:] or ["done"]
        out=("ok: " if r.returncode==0 else "skipped: ")+msg[0]
    except Exception as e:out="skipped: "+str(e)[:100]
    try:open(os.path.join(HERE,"pull.log"),"a",encoding="utf-8").write(time.strftime("%Y-%m-%d %H:%M:%S ")+out+"\n")
    except Exception:pass
    return out
def icon(on):
    im=Image.new("RGB",(64,64),(30,30,40));d=ImageDraw.Draw(im)
    d.pieslice((6,6,58,58),-90,200,fill=(60,180,110) if on else (140,140,140));d.ellipse((22,22,42,42),fill=(30,30,40));return im
def running():return srv is not None
def is_open():return win is not None and win.poll() is None
def refresh():tray.icon=icon(running());tray.update_menu()
def start(i=None,m=None):
    global srv
    if srv:return
    srv=server.make(PORT);threading.Thread(target=srv.serve_forever,daemon=True).start();refresh()
def stop(i=None,m=None):
    global srv
    close();
    if not srv:return
    srv.shutdown();srv.server_close();srv=None;refresh()
def browser():
    for p in (shutil.which("msedge"),r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",shutil.which("chrome"),r"C:\Program Files\Google\Chrome\Application\chrome.exe"):
        if p and os.path.exists(p):return p
def opn(i=None,m=None):
    global win
    start()
    if is_open():return
    b=browser()
    if b:  # dedicated profile => own process we can close from the tray
        win=subprocess.Popen([b,f"--app={URL}","--user-data-dir="+os.path.join(HERE,"profile"),"--no-first-run","--no-default-browser-check","--window-size=1280,860"])
    else:webbrowser.open(URL)
    refresh()
def close(i=None,m=None):
    global win
    if is_open():subprocess.run(["taskkill","/PID",str(win.pid),"/T","/F"],capture_output=True)
    win=None
    try:refresh()
    except Exception:pass
def quit_(i,m):quitting[0]=True;stop();i.stop()
tray=pystray.Icon("tasks",icon(False),"Task Dashboard",pystray.Menu(
    pystray.MenuItem("Open dashboard",opn,enabled=lambda i:not is_open(),default=True),
    pystray.MenuItem("Close dashboard",close,enabled=lambda i:is_open()),
    pystray.Menu.SEPARATOR,
    pystray.MenuItem("Start server",start,enabled=lambda i:not running()),
    pystray.MenuItem("Stop server",stop,enabled=lambda i:running()),
    pystray.Menu.SEPARATOR,
    pystray.MenuItem("Notify me now",lambda i,m:threading.Thread(target=nfy.show_now,daemon=True).start()),
    pystray.MenuItem("Send test notification",lambda i,m:threading.Thread(target=nfy.test,daemon=True).start()),
    pystray.MenuItem("Pull latest from GitHub",lambda i,m:threading.Thread(target=pull,daemon=True).start()),
    pystray.MenuItem("Quit",quit_)))
def setup(i):
    i.visible=True
    nfy.fallback=lambda m,t:i.notify(m,t);server.on_test=nfy.test;server.on_now=nfy.show_now;nfy.start()
    def go():
        pull()   # catch up with edits made on the deployed site (fast-forward only)
        if AUTO:  # login start: wait 90s for the system to settle
            i.title="Task Dashboard - starting in 90s";time.sleep(DELAY)
        if not quitting[0] and not running():start()
        i.title="Task Dashboard"
    threading.Thread(target=go,daemon=True).start()   # never opens the window by itself
tray.run(setup)
