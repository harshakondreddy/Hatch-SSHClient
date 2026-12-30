# The Windows side from end to end: the real window in a browser, on the real core, with this PC's PowerShell, files,
# clipboard and ssh-agent, against an SSH server that runs inside this test. No root and no users are needed.
# Run: cargo build --no-default-features --features dev, then: python tests/windows.py
# Needs: playwright (and "playwright install chromium"), asyncssh, Windows' OpenSSH client and kubectl.
import asyncio, base64, functools, http.server, os, pathlib, shutil, struct, subprocess, sys, tempfile, threading, time, urllib.request
import asyncssh
from playwright.sync_api import sync_playwright

if os.name != 'nt': sys.exit('This test is for Windows. On Linux run the other files in tests/.')
ROOT = pathlib.Path(__file__).resolve().parent.parent
DEV = os.environ.get('DEVSERVER', str(ROOT / 'src-tauri/target/debug/devserver.exe'))
# Not mkdtemp: Python gives its folder an "OWNER RIGHTS" entry, and Windows' OpenSSH refuses keys that carry it.
T = pathlib.Path(tempfile.gettempdir()).resolve() / f'hatch.{os.getpid()}.{int(time.time())}'
home, files = T / 'home', T / 'served'
for d in (home / '.ssh', home / 'Downloads', files): d.mkdir(parents=True)
PW = 'correct-horse-7'
CNT = fails = 0

def ok(name, good, detail=''):
    global CNT, fails
    CNT += 1; fails += not good
    print(('ok   ' if good else 'FAIL ') + name, '' if good else detail, flush=True)

def until(f, s=20):
    end = time.time() + s
    while time.time() < end:
        try:
            if f(): return True
        except Exception: pass
        time.sleep(.1)
    return False

def run(*a): return subprocess.run(a, capture_output=True, text=True, encoding='utf-8', errors='replace')
def ps(script): return run('powershell.exe', '-NoProfile', '-Command', script).stdout.strip()

# ---- the SSH server: password or the agent's key, a small shell, SFTP and tunnels
host_key = asyncssh.generate_private_key('ssh-ed25519')
agent_key = asyncssh.generate_private_key('ssh-ed25519')
(T / 'agent_key').write_bytes(agent_key.export_private_key())

class Server(asyncssh.SSHServer):
    def begin_auth(self, user): return True
    def password_auth_supported(self): return True
    def validate_password(self, user, password): return user == 'ops' and password == PW
    def public_key_auth_supported(self): return True
    def validate_public_key(self, user, key): return user == 'agent' and key.public_data == agent_key.public_data
    def connection_requested(self, host, port, orig_host, orig_port): return True

async def agent_keys(conn):
    """How many keys the client's agent offers through the forwarded channel."""
    reader, writer = await conn.open_agent_connection()
    writer.write(struct.pack('>IB', 1, 11))
    n = struct.unpack('>I', await reader.readexactly(4))[0]
    answer = await reader.readexactly(n)
    writer.close()
    return struct.unpack('>I', answer[1:5])[0] if answer[0] == 12 else -1

async def serve(process):
    if process.command: process.exit(0); return   # no bash and no /proc here
    process.stdout.write('fake$ ')
    while True:
        try: line = await process.stdin.readline()
        except asyncssh.TerminalSizeChanged: continue   # the window sizes the terminal after it opens
        except (asyncssh.BreakReceived, asyncssh.SignalReceived): break
        if not line: break
        word = line.strip()
        if word == 'agent':
            try: process.stdout.write(f'agent-keys={await agent_keys(process.channel.get_connection())}\r\n')
            except Exception as x: process.stdout.write(f'agent-none {type(x).__name__}\r\n')
        elif word: process.stdout.write(f'you said {word}\r\n')
        process.stdout.write('fake$ ')
    process.exit(0)

class Forwarded:   # asyncssh would make a Unix socket here; only its note that forwarding was asked for is wanted
    def close(self): pass
    def get_path(self): return 'forwarded'
async def agent_listener(conn): conn._agent_listener = Forwarded(); return True
asyncssh.SSHServerConnection.create_agent_listener = agent_listener

def ssh_server():
    loop = asyncio.new_event_loop(); asyncio.set_event_loop(loop)
    loop.run_until_complete(asyncssh.create_server(Server, '127.0.0.1', 2391, server_host_keys=[host_key], process_factory=serve,
        sftp_factory=lambda chan: asyncssh.SFTPServer(chan, chroot=str(files).encode()), agent_forwarding=True))
    loop.run_forever()
threading.Thread(target=ssh_server, daemon=True).start()

# ---- the ssh-agent Windows comes with
agent = ps("Set-Service ssh-agent -StartupType Manual; Start-Service ssh-agent; (Get-Service ssh-agent).Status") == 'Running'
if agent:
    run('ssh-add', '-D'); added = run('ssh-add', str(T / 'agent_key'))
    agent = added.returncode == 0
    if not agent: print('ssh-add:', added.stderr.strip())

# ---- the core and the window
E = dict(os.environ, USERPROFILE=str(home), PORT='2399')
E.pop('SSH_AUTH_SOCK', None)
dev = subprocess.Popen([DEV], env=E, stdout=subprocess.PIPE, stderr=open(T / 'err', 'w'))
dev.stdout.readline()

class Quiet(http.server.SimpleHTTPRequestHandler):
    extensions_map = {**http.server.SimpleHTTPRequestHandler.extensions_map, '.js': 'text/javascript'}   # the registry may say otherwise
    def log_message(self, *a): pass
web = http.server.ThreadingHTTPServer(('127.0.0.1', 2398), functools.partial(Quiet, directory=str(ROOT / 'ui')))
threading.Thread(target=web.serve_forever, daemon=True).start()
shots = pathlib.Path(os.environ.get('SHOTS', T)); shots.mkdir(exist_ok=True)

try:
  with sync_playwright() as p:
    b = p.chromium.launch()
    c = b.new_context(viewport=dict(width=1180, height=740), permissions=['clipboard-read', 'clipboard-write'])
    g = c.new_page(); errs = []
    g.on('pageerror', lambda e: errs.append(str(e)))
    g.on('console', lambda m: errs.append(m.text) if m.type == 'error' else None)
    g.goto('http://127.0.0.1:2398/?port=2399'); g.wait_for_function('window.ui')

    def api(cmd, a={}):
        return g.evaluate("async ([c,a])=>{const m=await import('/api.js');try{return {ok:await m.api(c,a)}}catch(e){return {err:String(e)}}}", [cmd, a])
    def call(cmd, a={}):
        r = api(cmd, a)
        if 'err' in r: raise RuntimeError(r['err'])
        return r.get('ok')
    txt = lambda: g.evaluate('()=>ui.text()')
    def see(t, s=30):
        found = until(lambda: t in txt(), s)
        if not found: print('   screen:', txt().strip()[-600:])
        return found
    def ent(s): g.keyboard.type(s); g.keyboard.press('Enter')
    panes = lambda: g.evaluate('()=>ui.panes.size')

    print('PART the window', flush=True)
    d = call('init')
    ok('the user is the one logged in to Windows', d['me'] == os.environ['USERNAME'], d['me'])
    ok('the home folder is written with slashes from "/"', d['home'] == '/' + str(home).replace('\\', '/'), d['home'])
    ok('no Keychain or Touch ID is offered', d['keychain'] is False)
    ok('the window knows it is on Windows', g.evaluate("()=>document.documentElement.classList.contains('win')"))
    ok('this computer is called This PC', 'This PC' in g.inner_text('#lb') and 'This Mac' not in g.inner_text('#lb'), g.inner_text('#lb')[:300])
    keys = g.evaluate("""async ()=>{const {winKey, slashed, unslashed, psq}=await import('/win.js'); const k=(code,m='')=>winKey({code,ctrlKey:m.includes('c'),shiftKey:m.includes('s'),altKey:m.includes('a'),metaKey:false});
      return [k('KeyK','c'), k('KeyW','c'), k('KeyR','c'), k('KeyK','cs'), k('KeyW','cs'), k('KeyV','c'), k('Tab','cs'), k('Digit3','c'), k('Backslash','as'), k('KeyQ','ca'), k('F5'),
              slashed('C:\\\\a\\\\b'), unslashed('/C:'), psq("C:/it's here")]}""")
    ok('Ctrl+letters stay with the shell, Ctrl+Shift belongs to the app', keys[:11] == [None, None, None, 'palette', 'close', 'paste', 'prev', 'tab3', 'down', None, 'none'], keys)
    ok('paths and PowerShell quoting', keys[11:] == ['/C:/a/b', 'C:/', "'C:/it''s here'"], keys[11:])

    print('PART PowerShell', flush=True)
    g.locator('.srv').filter(has=g.locator('b:text-is("This PC")')).first.dblclick()
    ok('a PowerShell terminal opens', see('PS '))
    ent('echo "sum=$(40+2)"'); ok('it runs commands', see('sum=42'))
    want = '5' if os.environ.get('PS51') else '7'
    ent('echo "version=$($PSVersionTable.PSVersion.Major)"'); ok(f'this run uses PowerShell {want}', see(f'version={want}'))
    pane = g.evaluate('()=>ui.active.id')
    (home / 'some folder').mkdir()
    ent("cd 'some folder'")
    ok('the folder is followed', until(lambda: call('cwd', {'id': pane}).endswith('/some folder')), call('cwd', {'id': pane}))
    ok('the window learns the folder too', until(lambda: g.evaluate('()=>ui.active.cwd').endswith('/some folder')))
    g.evaluate("()=>navigator.clipboard.writeText('echo pasted-ok')")
    g.keyboard.press('Control+v'); ok('Ctrl+V pastes', see('echo pasted-ok')); g.keyboard.press('Enter')
    # What is filled into a snippet, and a folder opened from the Files panel, reach PowerShell as written.
    nasty = "it's $env:USERNAME `n \"q\" & é [1]"
    for n, form in enumerate(('echo {v}', "echo '{v}'", 'echo "{v}"')):
        line = g.evaluate('([c,v])=>ui.fillIn(c,{v},null,true)', [f'Set-Content -Encoding utf8 -LiteralPath out{n}.txt -Value ' + form[5:], nasty])
        ent(line); got = lambda: (home / 'some folder' / f'out{n}.txt').read_text(encoding='utf-8-sig').rstrip('\r\n')
        ok(f'a filled snippet reaches PowerShell as typed: {form}', until(lambda: got() == nasty), (line, until(lambda: got() is not None, 2) and got()))
    (home / 'some folder' / 'a [1] b').mkdir()
    ent("Set-Location -LiteralPath 'a [1] b'"); ok('a folder with brackets is entered', until(lambda: call('cwd', {'id': pane}).endswith('/a [1] b')), call('cwd', {'id': pane}))
    ent("echo 'héllo ✓ 日本'"); ok('other alphabets are shown as written', until(lambda: txt().count('héllo ✓ 日本') >= 2), txt()[-300:])
    ent('Start-Sleep 60; echo ("wo" + "ke")'); time.sleep(2); g.keyboard.press('Control+c'); time.sleep(2); ent('echo ("after" + "-int")')   # an interrupt drops what is typed during it
    ok('Ctrl+C stops a running command', see('after-int', 15) and 'woke' not in txt())
    ent('cls'); g.set_viewport_size(dict(width=900, height=600)); time.sleep(1.5); cols = g.evaluate('()=>ui.active.term.cols')
    ent('echo "width=$($Host.UI.RawUI.WindowSize.Width)"'); ok('PowerShell learns the new size of the window', see(f'width={cols}', 10), cols)
    g.set_viewport_size(dict(width=1180, height=740)); time.sleep(1)
    ent('1..3 | ForEach-Object { "line-$_" }'); ok('output still reads after the resize', see('line-3'))
    size = lambda: max([x['size'] for x in call('logs') if x['open']], default=0)
    ok('the log of a running session shows its size', until(lambda: size() > 0, 10), call('logs'))
    ent('cls')
    g.keyboard.press('Control+Shift+K')
    ok('Ctrl+Shift+K searches', until(lambda: g.is_visible('#sheet') or g.is_visible('#menu') or g.is_visible('#dr') or g.is_visible('#pal'), 5))
    g.keyboard.press('Escape')
    g.click('.pane.on .tt'); g.keyboard.press('Control+Shift+Backslash'); ok('Ctrl+Shift+\\ splits', until(lambda: panes() == 2), panes())
    g.keyboard.press('Control+Shift+W'); ok('Ctrl+Shift+W closes a terminal', until(lambda: panes() == 1), panes())
    g.screenshot(path=str(shots / 'win-1-powershell.png'))
    g.click('.pane.on .tt'); ent('exit'); ok('the pane sees the shell end', until(lambda: not g.evaluate('()=>[...ui.panes.values()].some(p=>p.live)')))
    g.keyboard.press('Control+Shift+W'); until(lambda: panes() == 0)
    # A setting that runs commands in every new terminal here, and closing a terminal that is busy.
    call('save', {'sheet': 'Settings', 'rows': [{'id': 'startMac', 'value': 'echo ("started" + "-up")'}]})
    g.reload(); g.wait_for_function('window.ui'); time.sleep(.5)   # the window holds the settings, and saves what it holds
    conn_local = lambda: g.evaluate("()=>ui.connect('local').id")
    busy = conn_local(); ok('commands set to run at start do run', see('PS ') and see('started-up'), call('init')['Settings'])
    ent('ping -n 300 127.0.0.77'); pings = lambda: ps("(Get-CimInstance Win32_Process -Filter \"Name='PING.EXE'\" | Where-Object CommandLine -like '*127.0.0.77*' | Measure-Object).Count")
    ok('a long command runs', until(lambda: pings() == '1'), pings())
    call('close', {'id': busy}); ok('closing its terminal ends the command too, with nothing left behind', until(lambda: pings() == '0', 15), pings())
    call('save', {'sheet': 'Settings', 'rows': []})
    g.reload(); g.wait_for_function('window.ui'); time.sleep(.5)

    print('PART files, clipboard, keys', flush=True)
    ps("Set-Clipboard -Value 'from the clipboard é'")
    ok('the clipboard is read', call('clipboard') == 'from the clipboard é', repr(call('clipboard')))
    call('open', {'id': 900, 'files': True, 'host': 'local'})
    drives = call('ls', {'id': 900, 'path': '/'})
    ok('"/" lists the drives', 'C:' in [f['name'] for f in drives['files']], drives)
    at = call('ls', {'id': 900, 'path': '~'})
    ok('~ is the home folder', at['path'] == d['home'] and 'Downloads' in [f['name'] for f in at['files']], at['path'])
    note = d['home'] + '/notes.txt'
    call('write', {'id': 900, 'path': note, 'text': 'one', 'new': True})
    got = call('read', {'id': 900, 'path': note}); ok('a local file is written and read', got['text'] == 'one' and got['uid'] is None, got)
    call('rename', {'id': 900, 'path': note, 'to': d['home'] + '/Notes.txt'})
    ok('a name can change its capitals only', 'Notes.txt' in os.listdir(home), os.listdir(home))
    r = api('rename', {'id': 900, 'path': d['home'] + '/Notes.txt', 'to': d['home'] + '/Downloads'}); ok('a taken name is refused', 'taken' in r.get('err', ''), r)
    saved = call('save_output', {'name': 'a:b?.log', 'text': 'x'}); ok('saved output gets a name Windows allows', saved == 'Downloads/a_b_.log' and (home / saved).is_file(), saved)
    made = call('keygen', {'name': 'id_test', 'kind': 'ed25519', 'phrase': 'open sesame'})
    key = home / '.ssh/id_test'
    read = run('ssh-keygen', '-y', '-P', 'open sesame', '-f', str(key))
    ok('a new key opens with ssh-keygen and its passphrase', read.returncode == 0 and read.stdout.split()[1] == made['public'].split()[1], read.stderr)
    ok('its comment names this PC', made['public'].split()[2] == f"{os.environ['USERNAME']}@{os.environ['COMPUTERNAME'].lower()}", made['public'])
    (home / '.ssh/config').write_text('Host lab-a lab-b\n  HostName 10.9.8.7\n  User ops\n  Port 2200\n')
    r = api('import'); rows = r.get('ok') or []
    ok("~/.ssh/config is read with Windows' ssh", [(x['name'], x['address'], x['user'], x['port']) for x in rows] == [('lab-a', '10.9.8.7', 'ops', '2200'), ('lab-b', '10.9.8.7', 'ops', '2200')], r)
    ok('the computer is kept awake and let go again', 'ok' in api('awake', {'on': True}) and 'ok' in api('awake', {'on': False}))
    r = api('update_install'); ok('it says it cannot update itself', 'Windows' in r.get('err', ''), r)

    print('PART SSH and SFTP', flush=True)
    call('save', {'sheet': 'Hosts', 'rows': [
        {'id': 'a', 'name': 'box', 'address': '127.0.0.1', 'port': '2391', 'user': 'ops', 'password': PW},
        {'id': 'b', 'name': 'by-agent', 'address': '127.0.0.1', 'port': '2391', 'user': 'agent', 'forward': 'yes'}]})
    call('save', {'sheet': 'Hosts', 'rows': call('init')['Hosts']})   # a second save replaces the spreadsheet
    ok('the server list is saved', (pathlib.Path(home) / 'data/hosts.xlsx').is_file())
    g.reload(); g.wait_for_function('window.ui'); time.sleep(.5)
    conn = lambda h: g.evaluate('h=>ui.connect(h).id', h)
    conn('a')
    ok('the fingerprint is asked about', until(lambda: host_key.get_fingerprint() in g.inner_text('#sheet')), host_key.get_fingerprint())
    g.click('#sheet #ok')
    ok('logs in with the password', see('fake$'))
    ent('hello'); ok('the terminal works', see('you said hello'))
    ok('the server is kept in known_hosts', '[127.0.0.1]:2391 ssh-ed25519' in (home / '.ssh/known_hosts').read_text())
    call('open', {'id': 901, 'files': True, 'host': 'a'})
    up = home / 'up folder'; up.mkdir(); (up / 'one.bin').write_bytes(os.urandom(700_000)); (up / 'two.txt').write_text('two')
    call('upload', {'id': 901, 'path': '/', 'files': [d['home'] + '/up folder'], 'job': 1})
    ok('a folder is uploaded', (files / 'up folder/one.bin').read_bytes() == (up / 'one.bin').read_bytes() and (files / 'up folder/two.txt').read_text() == 'two')
    (up / 'two.txt').write_text('two again'); call('upload', {'id': 901, 'path': '/up folder', 'files': [d['home'] + '/up folder/two.txt'], 'job': 2})
    ok('a file is replaced', (files / 'up folder/two.txt').read_text() == 'two again')
    at = call('download', {'id': 901, 'files': ['/up folder'], 'to': '', 'job': 3})
    ok('a folder is downloaded to Downloads', at == [d['home'] + '/Downloads/up folder'] and (home / 'Downloads/up folder/one.bin').read_bytes() == (up / 'one.bin').read_bytes(), at)

    conn('b')
    if agent:
        ok("logs in with the key in Windows' ssh-agent", see('fake$'))
        ent('agent'); ok('the agent is forwarded to a server it is switched on for', see('agent-keys=1'))
    else: ok('the ssh-agent service of this machine started', False, 'could not start or fill ssh-agent')
    g.evaluate("h=>ui.connect(h)", 'a'); see('fake$'); ent('agent'); ok('and not to others', see('agent-none'))

    print('PART tunnel and Kubernetes', flush=True)
    call('save', {'sheet': 'Tunnels', 'rows': [{'id': 't', 'name': 'web', 'host': 'a', 'kind': 'Local', 'local': '2397', 'target': '127.0.0.1:2398'}]})
    call('tunnel', {'tunnel': 't', 'on': True})
    ok('a local tunnel carries a request', b'<title>Hatch</title>' in urllib.request.urlopen('http://127.0.0.1:2397/', timeout=20).read())
    call('tunnel', {'tunnel': 't', 'on': False})
    call('save', {'sheet': 'Clusters', 'rows': [{'id': 'p', 'name': 'pasted', 'source': 'paste'}]})
    config = 'apiVersion: v1\nkind: Config\nclusters:\n- name: c\n  cluster: {server: "http://127.0.0.1:1"}\ncontexts:\n- name: x\n  context: {cluster: c, user: u}\ncurrent-context: x\nusers:\n- name: u\n  user: {token: not-a-real-token}\n'
    r = api('kube', {'cluster': 'p', 'kind': 'pods', 'ns': '', 'config': config})
    ok('kubectl reads a pasted kubeconfig', 'This kubeconfig points to 127.0.0.1' in r.get('err', ''), r)
    ok('and no copy of it stays', not any((home / 'data/kube-run').glob('*')), list((home / 'data/kube-run').glob('*')))

    for n in range(10):
        g.evaluate("()=>window.uiEvent({ev:'menu',id:'close'})")
        if g.is_visible('#sheet .warn'): g.click('#sheet .warn')
    g.screenshot(path=str(shots / 'win-2-end.png'))
    ok('no errors in the window', not errs, errs[:4])
    b.close()
except Exception as x:
    import traceback; traceback.print_exc(); ok('the test ran to the end', False, str(x)[:300])
finally:
    dev.kill()
    if agent: run('ssh-add', '-D')
    err = (T / 'err').read_text(errors='replace')
    if err: print(err[-1500:])
    print(CNT, 'checks,', fails, 'failed')
    sys.exit(1 if fails else 0)
