# The installed app used the way a person uses it, on a real Windows desktop: real keystrokes and mouse (SendInput),
# German and French keyboard layouts, a file dragged out of Explorer, several text sizes, and a picture of the whole
# desktop at every step, with a video of the run. The window is read through WebView2's debugging port.
# For a throwaway machine (GitHub's runners): python tests/windows_desktop.py <Hatch.exe>
import ctypes, os, pathlib, shutil, socket, subprocess, sys, tempfile, time
from ctypes import wintypes as W
# pywinauto needs the "six" package, and tests/six.py would be found first: take this folder off the search path.
sys.path = [p for p in sys.path if pathlib.Path(p or '.').resolve() != pathlib.Path(__file__).resolve().parent]
from playwright.sync_api import sync_playwright
from PIL import ImageGrab
import imageio_ffmpeg, winreg

exe = sys.argv[1]
out = pathlib.Path(os.environ.get('SHOTS', 'shots')).resolve(); out.mkdir(parents=True, exist_ok=True)
CNT = fails = 0

def ok(name, good, detail=''):
    global CNT, fails
    CNT += 1; fails += not good
    print(('ok   ' if good else 'FAIL ') + name, '' if good else str(detail)[:900], flush=True)

def note(name, detail=''): print('NOTE ' + name, detail, flush=True)

def until(f, s=30):
    end = time.time() + s
    while time.time() < end:
        try:
            if f(): return True
        except Exception: pass
        time.sleep(.2)
    return False

shot_n = [0]
def shot(name):
    time.sleep(.6); shot_n[0] += 1
    ImageGrab.grab().save(out / f'{shot_n[0]:02d}-{name}.png', optimize=True)

# ---- Windows: windows, keys, mouse
u = ctypes.windll.user32; u.SetProcessDPIAware()
PUL = ctypes.POINTER(ctypes.c_ulong)
class KI(ctypes.Structure): _fields_ = [('wVk', W.WORD), ('wScan', W.WORD), ('dwFlags', W.DWORD), ('time', W.DWORD), ('dwExtraInfo', PUL)]
class MI(ctypes.Structure): _fields_ = [('dx', W.LONG), ('dy', W.LONG), ('mouseData', W.DWORD), ('dwFlags', W.DWORD), ('time', W.DWORD), ('dwExtraInfo', PUL)]
class _U(ctypes.Union): _fields_ = [('ki', KI), ('mi', MI)]
class INPUT(ctypes.Structure): _fields_ = [('type', W.DWORD), ('u', _U)]
def send(*items):
    for i in items:
        assert u.SendInput(1, ctypes.byref(i), ctypes.sizeof(INPUT)) == 1, ctypes.get_last_error()
        time.sleep(.012)
def key(scan=0, up=False, ext=False, char=None):
    flags = (2 if up else 0) | (4 if char else 8) | (1 if ext else 0)
    return INPUT(1, _U(ki=KI(0, ord(char) if char else scan, flags, 0, None)))
# scan codes: where a key is, whatever the layout prints on it
SC = {'ctrl': 0x1D, 'shift': 0x2A, 'alt': 0x38, 'enter': 0x1C, 'esc': 0x01, 'tab': 0x0F, 'b': 0x30, 'f': 0x21, 'k': 0x25, 't': 0x14, 'v': 0x2F, 'c': 0x2E, 'w': 0x11, 'n': 0x31, 'comma': 0x33, 'r': 0x13, 'o': 0x18}
def chord(*names):
    for n in names: send(key(SC[n]))
    for n in reversed(names): send(key(SC[n], up=True))
    time.sleep(.5)
def altgr(scan):
    send(key(SC['alt'], ext=True), key(scan), key(scan, up=True), key(SC['alt'], up=True, ext=True)); time.sleep(.15)
def type_text(t):
    for c in t: send(key(char=c), key(char=c, up=True))
def mouse(x, y, flags=0):
    cx, cy = u.GetSystemMetrics(0), u.GetSystemMetrics(1)
    send(INPUT(0, _U(mi=MI(int(x * 65535 / (cx - 1)), int(y * 65535 / (cy - 1)), 0, 0x8001 | flags, 0, None))))
def click(x, y): mouse(x, y); mouse(x, y, 2); mouse(x, y, 4)
def windows(title_has):
    found = []
    @ctypes.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)
    def each(h, _):
        if u.IsWindowVisible(h):
            b = ctypes.create_unicode_buffer(300); u.GetWindowTextW(h, b, 300)
            if title_has in b.value: found.append(h)
        return True
    u.EnumWindows(each, 0); return found
def place(h, x, y, w, hh):
    u.ShowWindow(h, 9); u.MoveWindow(h, x, y, w, hh, True); front(h)
def front(h):
    # Only a process that has just sent input may take the foreground. A mouse "move" of nothing does it;
    # a tap on Alt would put the window into its menu mode, where it stops answering.
    send(INPUT(0, _U(mi=MI(0, 0, 0, 0x0001, 0, None)))); u.SetForegroundWindow(h); time.sleep(.5)

# ---- a real SSH server (MSYS2's), for the app to talk to
T = pathlib.Path(tempfile.gettempdir()).resolve() / f'desk.{int(time.time())}'; srv = T / 'srv'; drop = T / 'from-explorer'
for d in (T, srv, drop): d.mkdir(parents=True, exist_ok=True)
MSYS = pathlib.Path(os.environ.get('MSYS2_ROOT', r'C:\msys64')) / 'usr/bin'
def posix(p): s = str(p).replace('\\', '/'); return '/' + s[0].lower() + s[2:]
for n in ('id', 'host'): subprocess.run([str(MSYS / 'ssh-keygen.exe'), '-q', '-t', 'ed25519', '-N', '', '-f', str(T / n)], check=True)
s = socket.socket(); s.bind(('127.0.0.1', 0)); PORT = s.getsockname()[1]; s.close()
(T / 'sshd_config').write_text('\n'.join([f'Port {PORT}', 'ListenAddress 127.0.0.1', f'HostKey {posix(T / "host")}', f'AuthorizedKeysFile {posix(T / "id.pub")}',
    'PasswordAuthentication no', 'StrictModes no', f'PidFile {posix(T / "pid")}', 'Subsystem sftp /usr/lib/ssh/sftp-server', '']), newline='\n')
sshd = subprocess.Popen([str(MSYS / 'sshd.exe'), '-D', '-e', '-f', posix(T / 'sshd_config')], stdout=open(T / 'sshd.log', 'w'), stderr=subprocess.STDOUT, env=dict(os.environ, PATH=f'{MSYS}{os.pathsep}{os.environ["PATH"]}'))
def listening():
    socket.create_connection(('127.0.0.1', PORT), 1).close(); return True
assert until(listening, 20), (T / 'sshd.log').read_text()
(drop / 'dragged-from-explorer.txt').write_text('dropped\n')

# ---- the app, started like any program, with the debugging port open so the window can be read
POLICY = r'Software\Policies\Microsoft\Edge\WebView2\AdditionalBrowserArguments'
def policy(args):
    for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        try:
            with winreg.CreateKey(hive, POLICY) as k: winreg.SetValueEx(k, pathlib.Path(exe).name, 0, winreg.REG_SZ, args)
        except PermissionError: pass
def launch(p, scale=None):
    args = '--remote-debugging-port=9222' + (f' --force-device-scale-factor={scale}' if scale else ''); policy(args)
    app = subprocess.Popen([exe], env=dict(os.environ, WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS=args))
    box = {}
    def connect():
        b = p.chromium.connect_over_cdp('http://127.0.0.1:9222')
        if until(lambda: any(x.evaluate('()=>!!window.ui') for c in b.contexts for x in c.pages), 10):
            box['b'] = b; return True
        b.close(); return False
    assert until(connect, 120), 'the window did not come up'
    g = next(x for c in box['b'].contexts for x in c.pages if x.evaluate('()=>!!window.ui'))
    g.on('pageerror', lambda e: errs.append(str(e)))
    assert until(lambda: windows('Hatch'), 20), 'no window called Hatch'
    return app, box['b'], g, windows('Hatch')[0]
def quit_app(app, b):
    b.close(); subprocess.run(['taskkill', '/F', '/T', '/PID', str(app.pid)], capture_output=True); time.sleep(2)

errs = []
SW, SH = u.GetSystemMetrics(0), u.GetSystemMetrics(1); note('the desktop is', f'{SW}x{SH}')
video = subprocess.Popen([imageio_ffmpeg.get_ffmpeg_exe(), '-y', '-loglevel', 'error', '-f', 'gdigrab', '-framerate', '4', '-i', 'desktop', '-vf', 'scale=1280:-2', '-c:v', 'libx264', '-preset', 'veryfast', '-pix_fmt', 'yuv420p', str(out / 'run.mp4')], stdin=subprocess.PIPE)
app = b = None

def as_downloaded(setup):
    """What someone sees who downloads the installer: Windows' warning for a program it does not know. Only looked at."""
    marked = T / 'Hatch-setup-from-the-web.exe'; shutil.copy(setup, marked)
    with open(str(marked) + ':Zone.Identifier', 'w') as f: f.write('[ZoneTransfer]\r\nZoneId=3\r\n')
    subprocess.Popen(['explorer.exe', str(marked)])
    # The warning fills the middle of the screen with one blue. On a slow machine it takes a minute to arrive.
    def there():
        r, g_, b_ = ImageGrab.grab().getpixel((SW // 2, SH // 2))[:3]; return r < 40 and 80 < g_ < 140 and b_ > 160
    came = until(there, 120); shot('downloaded-installer-warning')
    if not came: note('no warning appeared for the downloaded installer'); return
    click(SW // 2 + 190, SH // 2 + 165)          # "Don't run", which sits at the same place from the middle on every screen
    ok('the downloaded installer is stopped by SmartScreen until the person decides', until(lambda: not there(), 20)); shot('after-dont-run')

def title(hw):
    buf = ctypes.create_unicode_buffer(300); u.GetWindowTextW(hw, buf, 300); return buf.value

try:
  subprocess.run(['powershell.exe', '-NoProfile', '-Command', '(New-Object -ComObject Shell.Application).MinimizeAll()']); time.sleep(2)
  if os.environ.get('SETUP'): as_downloaded(os.environ['SETUP'])
  with sync_playwright() as p:
    app, b, g, h = launch(p)
    W_, H_ = min(1400, SW - 20), min(860, SH - 60); place(h, 0, 0, W_, H_)
    text = lambda: g.evaluate('()=>ui.text()')
    def lib(k): g.evaluate('k=>ui.lib(k)', k); time.sleep(.4)
    def origin():
        pt = W.POINT(0, 0); u.ClientToScreen(h, ctypes.byref(pt)); return pt.x, pt.y
    def at(selector):
        """The middle of something in the window, in desktop pixels."""
        g.locator(selector).first.scroll_into_view_if_needed(); r = g.locator(selector).first.bounding_box(); k = g.evaluate('devicePixelRatio'); x, y = origin()
        return int(x + (r['x'] + r['width'] / 2) * k), int(y + (r['y'] + r['height'] / 2) * k)
    def real_click(selector): front(h); click(*at(selector)); time.sleep(.5)
    shot('first-start')
    note('the window says', repr(g.inner_text('body')[:300]))

    # Add a server by clicking and typing, as a person does.
    real_click('#ns'); shot('add-server-form')
    for field, value in (('#ha', '127.0.0.1'), ('#hp', str(PORT)), ('#hn', 'lab server')):
        real_click(field); g.evaluate('s=>document.querySelector(s).select()', field); type_text(value)
    real_click('#has [data-v=key]'); real_click('#hu'); type_text(os.environ['USERNAME']); real_click('#hk'); type_text(str(T / 'id'))
    shot('add-server-filled'); real_click('#sheet #go')
    ok('a server typed into the form connects', until(lambda: (g.is_visible('#sheet #ok') and 'First time' in g.inner_text('#sheet')) or g.evaluate('()=>ui.active?.ready===true'), 40), g.inner_text('body')[-300:])
    if g.is_visible('#sheet #ok'): shot('first-time-question'); real_click('#sheet #ok')
    ok('and reaches a shell', until(lambda: g.evaluate('()=>ui.active?.ready===true'), 40), text()[-300:])
    front(h); type_text('echo real-keys-$((6*7))'); chord('enter')
    ok('real keystrokes reach the server', until(lambda: 'real-keys-42' in text()), text()[-300:]); shot('terminal')

    # The shortcuts, pressed for real.
    front(h); chord('ctrl', 'shift', 'b'); ok('Ctrl+Shift+B opens the files', until(lambda: g.is_visible('#files'), 10))
    time.sleep(8); bar = g.inner_text('#st'); ok('the bottom bar shows no broken figures', 'NaN' not in bar, bar); shot('files-panel')
    g.fill('#pi', posix(srv)); g.press('#pi', 'Enter'); time.sleep(1.5)
    front(h); chord('ctrl', 'shift', 'k'); ok('Ctrl+Shift+K opens the palette', until(lambda: g.evaluate("()=>document.activeElement?.tagName==='INPUT'"), 10)); shot('palette'); chord('esc')
    real_click('.pane.on .tt'); chord('ctrl', 'shift', 'f'); ok('Ctrl+Shift+F opens find', until(lambda: g.is_visible('.pane.on .fb input'), 10)); shot('find'); chord('esc')

    # A file dragged out of Explorer onto the file list.
    try:
        subprocess.Popen(['explorer.exe', str(drop)])
        assert until(lambda: windows('from-explorer'), 30), 'Explorer did not open'
        ex = windows('from-explorer')[0]; place(ex, SW // 2, 40, SW // 2 - 10, 500); place(h, 0, 0, SW // 2, H_)
        from pywinauto import Desktop
        item = Desktop(backend='uia').window(handle=ex).descendants(control_type='ListItem', title='dragged-from-explorer.txt')
        if not item: item = [i for i in Desktop(backend='uia').window(handle=ex).descendants(control_type='ListItem') if 'dragged' in i.window_text()]
        r = item[0].rectangle(); front(ex); sx, sy = r.left + 20, (r.top + r.bottom) // 2
        if g.is_hidden('#files'): front(h); chord('ctrl', 'shift', 'b'); front(ex)
        tx, ty = at('#files'); shot('before-drag')
        mouse(sx, sy); mouse(sx, sy, 2)
        for i in range(1, 41): mouse(sx + (tx - sx) * i // 40, sy + (ty - sy) * i // 40); time.sleep(.03)
        time.sleep(.8); shot('dragging'); mouse(tx, ty, 4)
        ok('a file dragged from Explorer is uploaded', until(lambda: (srv / 'dragged-from-explorer.txt').exists(), 30), (os.listdir(srv), (sx, sy, tx, ty))); shot('after-drop')
        u.PostMessageW(ex, 0x0010, 0, 0); time.sleep(1); place(h, 0, 0, W_, H_)
    except Exception as x: ok('a file dragged from Explorer is uploaded', False, repr(x)); shot('drag-failed')

    # AltGr on German and French keyboards, into a server shell and into PowerShell.
    def layout(klid):
        hkl = u.LoadKeyboardLayoutW(klid, 1)
        class GUI(ctypes.Structure): _fields_ = [('cb', W.DWORD), ('flags', W.DWORD), ('active', W.HWND), ('focus', W.HWND), ('capture', W.HWND), ('menu', W.HWND), ('move', W.HWND), ('caret', W.HWND), ('rc', W.RECT)]
        i = GUI(cb=ctypes.sizeof(GUI)); front(h); u.GetGUIThreadInfo(u.GetWindowThreadProcessId(h, None), ctypes.byref(i))
        for w in {h, i.focus, u.GetForegroundWindow()}:
            if w: u.PostMessageW(w, 0x50, 0, W.HWND(hkl))
        time.sleep(1)
    WANT = {'00000407': ('German', [(0x10, '@'), (0x09, '['), (0x0A, ']'), (0x08, '{'), (0x0B, '}'), (0x0C, '\\'), (0x56, '|'), (0x1B, '~')]),
            '0000040c': ('French', [(0x0B, '@'), (0x05, '{'), (0x09, '\\'), (0x07, '|'), (0x06, '['), (0x0C, ']'), (0x0D, '}'), (0x04, '#')])}
    real_click('.pane.on .tt')
    for where in ('a server', 'PowerShell'):
        if where == 'PowerShell':
            g.evaluate("()=>ui.connect('local')"); until(lambda: 'PS ' in text(), 60); time.sleep(1); real_click('.pane.on .tt')
        for klid, (name, keys) in WANT.items():
            layout(klid); type_text('x');
            for scan, _ in keys: altgr(scan)
            want = 'x' + ''.join(c for _, c in keys); until(lambda: want in text().replace('\n', ''), 15)
            ok(f'{name} AltGr characters arrive in {where}', want in text().replace('\n', ''), (want, text().strip()[-120:]))
            shot(f'altgr-{name}-{where.split()[-1]}'); chord('ctrl', 'c'); time.sleep(.5)
        if where == 'PowerShell':
            # Many presses in a row, at a fast typist's pace: none may go missing.
            layout('0000040c'); type_text('echo y')
            for _ in range(60): altgr(0x06)
            got = lambda: text().split('echo y')[-1].replace('\n', '').count('[')
            ok('60 AltGr presses in a row all arrive', until(lambda: got() == 60, 20), got()); chord('ctrl', 'c'); time.sleep(.5)
        layout('00000409')
    front(h); subprocess.run(['powershell.exe', '-NoProfile', '-Command', "Set-Clipboard 'echo pasted-text'"])
    chord('ctrl', 'v'); chord('enter'); ok('Ctrl+V pastes into PowerShell', until(lambda: text().count('pasted-text') >= 2, 15), text()[-200:])

    # Each screen, then settings, dark and light.
    front(h); chord('ctrl', 'shift', 't'); ok('Ctrl+Shift+T shows the servers', until(lambda: g.is_visible('#hq'), 10))
    # The browser under the window has its own keys. Reloading would lose every tab.
    for name, keys in (('Ctrl+R', ('ctrl', 'r')), ('Ctrl+Shift+R', ('ctrl', 'shift', 'r'))):
        g.evaluate("()=>window.mark=1"); front(h); chord(*keys); time.sleep(3)
        try: kept = g.evaluate("()=>window.mark===1")
        except Exception: kept = False
        ok(f'{name} on the server list does not reload the app', kept)
        if not kept: g.wait_for_function('window.ui'); time.sleep(1)
    for k in ('servers', 'sftp', 'kube', 'logins', 'tunnel', 'snip'): lib(k); shot('screen-' + k)
    lib('tunnel'); real_click('#ta'); type_text('18099'); real_click('#tb2'); type_text(f'127.0.0.1:{PORT}'); real_click('#tadd')
    ok('a tunnel added by hand opens its port', until(lambda: socket.create_connection(('127.0.0.1', 18099), 2).recv(4) == b'SSH-', 30)); shot('tunnel-on')
    lib('servers'); front(h); chord('ctrl', 'comma'); ok('Ctrl+, opens the settings', until(lambda: g.is_visible('#pn'), 10))
    for look in ('dark', 'light'):
        real_click(f'#pg .seg[data-g=look] [data-v={look}]'); time.sleep(1); shot(f'settings-{look}')
        real_click('#pd'); shot(f'servers-{look}'); front(h); chord('ctrl', 'comma'); until(lambda: g.is_visible('#pn'), 10)
    edge = g.evaluate("()=>{const r=s=>document.querySelector(s).getBoundingClientRect();return [r('#page').right-r('#pd').right, r('#pd').left-r('#pmax').left, r('#pmax').left-r('#pmin').left]}")
    ok('the Settings panel has its buttons where Windows has them', edge[0] < 3 and edge[1] > 0 and edge[2] > 0, edge)
    for page in ('color', 'data', 'logs', 'keys'): real_click(f'#pn [data-g={page}]'); shot('settings-' + page)
    real_click('#pd')

    # Command Prompt as the local terminal, chosen in Settings: the file list follows it too.
    front(h); chord('ctrl', 'comma'); until(lambda: g.is_visible('#pn'), 10); real_click('#pn [data-g=data]'); shot('settings-local-terminal')
    g.select_option('#lsh', 'cmd'); real_click('#pd'); g.evaluate("()=>ui.connect('local')")
    ok('Command Prompt opens', until(lambda: text().rstrip().endswith('>') and 'PS ' not in text(), 60), text()[-200:]); real_click('.pane.on .tt'); type_text('cd /d C:\\Windows'); chord('enter')
    if g.is_hidden('#files'): front(h); chord('ctrl', 'shift', 'b')
    ok('and the file list follows its folder', until(lambda: 'Windows' in g.input_value('#pi'), 20), g.input_value('#pi')); shot('command-prompt')
    front(h); chord('ctrl', 'comma'); until(lambda: g.is_visible('#pn'), 10); real_click('#pn [data-g=data]'); g.select_option('#lsh', 'ps'); real_click('#pd')

    # WSL as the local terminal, where the machine has one.
    if os.environ.get('WSL_OK'):
        front(h); chord('ctrl', 'comma'); until(lambda: g.is_visible('#pn'), 10); real_click('#pn [data-g=data]'); g.select_option('#lsh', 'wsl'); real_click('#pd')
        g.evaluate("()=>ui.connect('local')"); until(lambda: text().rstrip().endswith(('#', '$')), 60); real_click('.pane.on .tt'); type_text('echo wsl-$((40+2)) $(uname -s)'); chord('enter')
        ok('WSL opens as the local terminal and runs Linux', until(lambda: 'wsl-42 Linux' in text(), 30), text()[-300:]); shot('wsl')
        front(h); chord('ctrl', 'comma'); until(lambda: g.is_visible('#pn'), 10); real_click('#pn [data-g=data]'); g.select_option('#lsh', 'ps'); real_click('#pd')
    else: note('WSL was not tried: this machine has none')

    # A terminal in a window of its own.
    g.evaluate("()=>ui.connect('local')"); until(lambda: text().rstrip().endswith('>'), 60); real_click('.pane.on .tt')
    front(h); chord('ctrl', 'shift', 'o')   # the new window is not listed over CDP, so Windows is asked about it
    ok('Ctrl+Shift+O opens the terminal in its own window', until(lambda: u.GetForegroundWindow() != h and title(u.GetForegroundWindow()).startswith('This PC'), 30), title(u.GetForegroundWindow())); time.sleep(3)
    own = u.GetForegroundWindow(); type_text('echo popped-$((6*7))'); chord('enter')
    ok('and what is typed there runs', until(lambda: 'popped-42' in text(), 20), (text()[-200:], 'in front:', title(u.GetForegroundWindow()))); shot('own-window')
    # A long line typed as fast as keys can be sent: every key arrives, and in order.
    type_text("$k = '" + 'abcdefghij' * 10 + "'; 'keys=' + ($k -ceq ('abcdefghij' * 10))"); chord('enter')
    ok('100 characters typed fast in its own window all arrive, in order', until(lambda: 'keys=True' in text(), 20), (text()[-300:], 'in front:', title(u.GetForegroundWindow())))
    u.PostMessageW(own, 0x0010, 0, 0)                                                      # its close button
    ok('closing that window puts the terminal back', until(lambda: not u.IsWindowVisible(own) and g.locator('.pane .away').count() == 0, 20)); shot('own-window-closed')

    # What Windows people do with a window: minimize and start it again, maximize, the close button.
    before = len(windows('Hatch')); u.ShowWindow(h, 6); time.sleep(1); again = subprocess.Popen([exe])
    ok('starting it again while it runs brings the one window back', until(lambda: again.poll() is not None and not u.IsIconic(h), 30) and len(windows('Hatch')) == before, (again.poll(), bool(u.IsIconic(h)), len(windows('Hatch')), before))
    u.ShowWindow(h, 3); time.sleep(1); shot('maximized')
    u.PostMessageW(h, 0x0010, 0, 0)
    ok('the close button asks first while terminals are open', until(lambda: 'Quit Hatch?' in g.inner_text('#sheet'), 10)); shot('quit-question')
    real_click('#sheet #ok')
    ok('and Quit ends the program', until(lambda: app.poll() is not None, 30)); b.close(); app = None
    app, b, g, h = launch(p); time.sleep(2)
    ok('it comes back maximized, as it was left', bool(u.IsZoomed(h))); shot('reopened'); u.ShowWindow(h, 9); time.sleep(1)

    # Small and large windows.
    for w, hh in ((660, 440), (SW, SH - 40)):
        place(h, 0, 0, w, hh); shot(f'window-{w}x{hh}')
    quit_app(app, b); app = None

    # Larger text, as a 125% or 150% screen draws it.
    for scale in (1.25, 1.5):
        app, b, g, h = launch(p, scale); place(h, 0, 0, min(SW, 1400), SH - 40); time.sleep(1)
        ok(f'at {int(scale * 100)}% the window is drawn larger', abs(g.evaluate('devicePixelRatio') - scale) < .01, g.evaluate('devicePixelRatio'))
        shot(f'scale-{int(scale * 100)}-servers'); real_click('#ns'); shot(f'scale-{int(scale * 100)}-add-server'); chord('esc')
        lib('sftp'); shot(f'scale-{int(scale * 100)}-sftp')
        # Larger text with two terminals and the files open.
        g.evaluate("()=>ui.connect('local')"); until(lambda: 'PS ' in g.evaluate('()=>ui.text()'), 60); g.evaluate("()=>document.querySelector('#tools [data-t=right]').click()")
        ok(f'at {int(scale * 100)}% a second terminal opens beside the first', until(lambda: g.evaluate('()=>ui.panes.size') == 2, 30))
        front(h)
        if g.is_hidden('#files'): chord('ctrl', 'shift', 'b')
        time.sleep(3); shot(f'scale-{int(scale * 100)}-split-files'); quit_app(app, b); app = None
    ok('no errors in the window', not errs, errs[:4])
except Exception as x:
    import traceback; traceback.print_exc(); ok('ran to the end', False, x); shot('stopped-here')
finally:
    if app: subprocess.run(['taskkill', '/F', '/T', '/PID', str(app.pid)], capture_output=True)
    sshd.kill()
    try: video.communicate(b'q', timeout=60)
    except Exception: video.kill()
    subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), '-y', '-loglevel', 'error', '-i', str(out / 'run.mp4'), '-vf', 'fps=1/20', str(out / 'video-%02d.png')])
    for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        try:
            with winreg.OpenKey(hive, POLICY, 0, winreg.KEY_SET_VALUE) as k: winreg.DeleteValue(k, pathlib.Path(exe).name)
        except OSError: pass
    print(CNT, 'checks,', fails, 'failed')
    sys.exit(1 if fails or not CNT else 0)
