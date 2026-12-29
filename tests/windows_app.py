# The installed app itself, driven through WebView2: it starts, the window talks to the core over Tauri, PowerShell
# runs, and a terminal moves into a window of its own. Run after installing: python tests/windows_app.py <Hatch.exe>
import os, pathlib, subprocess, sys, tempfile, time
from playwright.sync_api import sync_playwright

exe = sys.argv[1]
shots = pathlib.Path(os.environ.get('SHOTS', tempfile.mkdtemp())); shots.mkdir(exist_ok=True)
CNT = fails = 0

def ok(name, good, detail=''):
    global CNT, fails
    CNT += 1; fails += not good
    print(('ok   ' if good else 'FAIL ') + name, '' if good else detail, flush=True)

def until(f, s=30):
    end = time.time() + s
    while time.time() < end:
        try:
            if f(): return True
        except Exception: pass
        time.sleep(.2)
    return False

app = subprocess.Popen([exe], env=dict(os.environ, WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS='--remote-debugging-port=9222'))
try:
  with sync_playwright() as p:
    box = {}
    def connect():
        box['b'] = p.chromium.connect_over_cdp('http://127.0.0.1:9222'); return True
    ok('the app starts and shows its window', until(connect, 90) and app.poll() is None, app.poll())
    pages = lambda: [x for c in box['b'].contexts for x in c.pages]
    ok('the page is loaded', until(lambda: any(x.evaluate('()=>!!window.ui') for x in pages()), 60), [x.url for x in pages()])
    g = next(x for x in pages() if x.evaluate('()=>!!window.ui'))
    errs = []; g.on('pageerror', lambda e: errs.append(str(e)))
    ok('it runs inside Tauri', g.evaluate('()=>!!window.__TAURI__'))
    ok('the server list came from the core', until(lambda: 'This PC' in g.inner_text('#lb')), g.inner_text('body')[:300])
    g.locator('.srv').filter(has=g.locator('b:text-is("This PC")')).first.dblclick()
    ok('PowerShell opens', until(lambda: 'PS ' in g.evaluate('()=>ui.text()'), 60), g.evaluate('()=>ui.text()')[-300:])
    g.keyboard.type('echo "sum=$(40+2)"'); g.keyboard.press('Enter')
    ok('keys reach it and output comes back', until(lambda: 'sum=42' in g.evaluate('()=>ui.text()')), g.evaluate('()=>ui.text()')[-300:])
    g.screenshot(path=str(shots / 'app-1.png'))
    g.keyboard.press('Control+Shift+O')
    own = lambda: [x for x in pages() if 'pop.html' in x.url]
    ok('a terminal opens in its own window', until(lambda: own() and own()[0].evaluate('()=>!!window.popup')), [x.url for x in pages()])
    if own():
        ok('with the history', until(lambda: own()[0].evaluate("()=>Array.from({length:popup.term.buffer.active.length},(_,i)=>popup.term.buffer.active.getLine(i).translateToString(true)).join('\\n')").find('sum=42') >= 0))
        own()[0].screenshot(path=str(shots / 'app-2-own-window.png'))
        own()[0].keyboard.press('Control+Shift+W'); ok('and closes again', until(lambda: not own()))
    ok('no errors in the window', not errs, errs[:4])
finally:
    subprocess.run(['taskkill', '/F', '/T', '/PID', str(app.pid)], capture_output=True)
    print(CNT, 'checks,', fails, 'failed')
    sys.exit(1 if fails or not CNT else 0)
