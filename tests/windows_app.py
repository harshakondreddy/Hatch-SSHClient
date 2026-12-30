# The installed app itself, driven through WebView2: it starts, the window talks to the core over Tauri, PowerShell
# runs, and a terminal moves into a window of its own. Run after installing: python tests/windows_app.py <Hatch.exe>
import os, pathlib, subprocess, sys, tempfile, time, urllib.request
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

# WebView2 takes the debugging port from the variable below or from this policy. In a process run as administrator,
# as on GitHub's machines, only the machine-wide one counts.
import winreg
POLICY = r'Software\Policies\Microsoft\Edge\WebView2\AdditionalBrowserArguments'
set_in = []
for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
    try:
        with winreg.CreateKey(hive, POLICY) as k: winreg.SetValueEx(k, pathlib.Path(exe).name, 0, winreg.REG_SZ, '--remote-debugging-port=9222')
        set_in.append(hive)
    except PermissionError: pass
app = subprocess.Popen([exe], env=dict(os.environ, WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS='--remote-debugging-port=9222'))
try:
  with sync_playwright() as p:
    box = {}
    pages = lambda: [x for c in box['b'].contexts for x in c.pages]
    def connect():
        try:
            box['b'] = p.chromium.connect_over_cdp('http://127.0.0.1:9222')
            # The port answers before the window exists, and a connection made that early may never see it: start over.
            if until(lambda: any(x.evaluate('()=>!!window.ui') for x in pages()), 10): return True
            box['why'] = f'no page: {[x.url for x in pages()]} of ' + urllib.request.urlopen('http://127.0.0.1:9222/json/list', timeout=10).read().decode()[:600]
            box.pop('b').close()
        except Exception as x: box['why'] = str(x)[:300]
        return False
    ok('the app starts and shows its window', until(connect, 120) and app.poll() is None, (app.poll(), box.get('why')))
    if 'b' not in box:
        print(subprocess.run(['powershell.exe', '-NoProfile', '-Command', "Get-CimInstance Win32_Process | Where-Object Name -match 'Hatch|msedgewebview2' | ForEach-Object { $_.Name + ' ' + $_.CommandLine }"], capture_output=True, text=True).stdout[:4000])
        raise SystemExit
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
    # A new window reaches Playwright only while it is talking to a page: ask the main one, not just sleep.
    own = lambda: g.wait_for_timeout(100) or [x for x in pages() if 'pop.html' in x.url]
    ok('a terminal opens in its own window', until(lambda: own() and own()[0].evaluate('()=>!!window.popup')), [x.url for x in pages()])
    if not own():
        print('   popped:', g.evaluate('()=>[...ui.panes.values()].map(p=>[p.id,!!p.popped,!!p.cut])'), 'window says:', g.inner_text('body')[-400:])
        print('   targets:', urllib.request.urlopen('http://127.0.0.1:9222/json/list', timeout=10).read().decode()[:1500])
        g.screenshot(path=str(shots / 'app-2-failed.png'))
    if own():
        ok('with the history', until(lambda: own()[0].evaluate("()=>Array.from({length:popup.term.buffer.active.length},(_,i)=>popup.term.buffer.active.getLine(i).translateToString(true)).join('\\n')").find('sum=42') >= 0))
        own()[0].screenshot(path=str(shots / 'app-2-own-window.png'))
        own()[0].click('.xterm-screen'); own()[0].keyboard.press('Control+Shift+W'); ok('and closes again', until(lambda: not own()), [x.url for x in pages()])
    listed = "()=>{const f=[...document.querySelectorAll('#files .file')];return f.length>0&&f.every(x=>!x.title.includes('access')&&!x.querySelector('.perm').textContent)&&document.getElementById('fp').classList.contains('noperm')}"
    if g.evaluate("()=>document.getElementById('fp').hidden"): g.click('#tools [data-t=dir]')
    ok('files on this PC show no made-up permissions', until(lambda: g.evaluate(listed)), g.evaluate("()=>document.getElementById('files').innerHTML.slice(0,300)"))
    g.keyboard.press('Control+Comma'); until(lambda: g.locator('#pn [data-g=data]').count()); g.click('#pn [data-g=data]')
    ok('the local terminal choice looks like the other choices', g.locator('select.field#lsh').count() == 1)
    g.keyboard.press('Escape')
    ok('no errors in the window', not errs, errs[:4])
finally:
    for hive in set_in:
        with winreg.OpenKey(hive, POLICY, 0, winreg.KEY_SET_VALUE) as k: winreg.DeleteValue(k, pathlib.Path(exe).name)
    subprocess.run(['taskkill', '/F', '/T', '/PID', str(app.pid)], capture_output=True)
    print(CNT, 'checks,', fails, 'failed')
    sys.exit(1 if fails or not CNT else 0)
