# What the tests against real OpenSSH servers share: two sshd instances with key login only, the core's test build, the
# window in a headless browser and the helpers that drive it. Importing it starts all of that; finish() ends it.
import atexit, functools, hashlib, http.server, os, pathlib, shutil, socket, socketserver, subprocess, sys, tempfile, threading, time, urllib.request
from playwright.sync_api import sync_playwright

WIN = os.name == 'nt'
ROOT = pathlib.Path(__file__).resolve().parent.parent
DEV = os.environ.get('DEVSERVER', str(ROOT / 'src-tauri/target/debug' / ('devserver.exe' if WIN else 'devserver')))
# Not mkdtemp: Python gives its folder an "OWNER RIGHTS" entry, and Windows' OpenSSH refuses keys that carry it.
T = pathlib.Path(tempfile.gettempdir()).resolve() / f'hatchd.{os.getpid()}.{int(time.time())}'
home, srv = T / 'home', T / 'srv'
for d in (home / '.ssh', home / 'Downloads', srv / 'a', srv / 'b'): d.mkdir(parents=True)
MSYS = pathlib.Path(os.environ.get('MSYS2_ROOT', r'C:\msys64')) / 'usr'
def tool(name): return str(MSYS / 'bin' / f'{name}.exe') if WIN else shutil.which(name)
USER = os.environ['USERNAME'] if WIN else os.environ.get('USER', 'root')
CNT = fails = 0

def ok(name, good, detail=''):
    global CNT, fails
    CNT += 1; fails += not good
    print(('ok   ' if good else 'FAIL ') + name, '' if good else str(detail)[:900], flush=True)

def until(f, s=30):
    end = time.time() + s
    while time.time() < end:
        try:
            if f(): return True
        except Exception: pass
        time.sleep(.15)
    return False

def run(*a, **k): return subprocess.run(a, capture_output=True, text=True, encoding='utf-8', errors='replace', **k)
def posix(p):
    """A Windows path as the MSYS sshd and its shell know it."""
    s = str(p).replace('\\', '/')
    return '/' + s[0].lower() + s[2:] if WIN else s
def digest(p): return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()
def free():
    s = socket.socket(); s.bind(('127.0.0.1', 0)); p = s.getsockname()[1]; s.close(); return p

# ---- keys: one plain, one with a passphrase, one RSA
keygen = tool('ssh-keygen') if WIN else 'ssh-keygen'
def make(name, kind='ed25519', phrase=''):
    r = run(keygen, '-q', '-t', kind, '-N', phrase, '-C', name, '-f', str(home / '.ssh' / name)); assert r.returncode == 0, r.stderr
for n, k, p in (('plain', 'ed25519', ''), ('locked', 'ed25519', 'open sesame'), ('rsa', 'rsa', ''), ('host', 'ed25519', '')): make(n, k, p)
allowed = T / 'allowed'
def allow(line): allowed.open('a', newline='\n').write(line.strip() + '\n')
for n in ('plain', 'locked', 'rsa'): allow((home / f'.ssh/{n}.pub').read_text())

# ---- two real servers
servers = {}
def sshd(name):
    port = free(); conf = T / f'sshd_{name}'
    conf.write_text('\n'.join([f'Port {port}', 'ListenAddress 127.0.0.1', f'HostKey {posix(home / ".ssh/host")}', f'AuthorizedKeysFile {posix(allowed)}',
        'PasswordAuthentication no', 'PubkeyAuthentication yes', 'StrictModes no', f'PidFile {posix(T / (name + ".pid"))}', 'AllowTcpForwarding yes',
        'AllowAgentForwarding yes', 'PermitRootLogin yes', 'MaxStartups 200:30:300', f'Subsystem sftp {"/usr/lib/ssh/sftp-server" if WIN else "internal-sftp"}', '']), newline='\n')
    # The tests connect and give up hundreds of times in seconds. A newer sshd would start refusing this computer for that.
    server = tool('sshd') if WIN else '/usr/sbin/sshd'
    if run(server, '-t', '-f', posix(conf), '-o', 'PerSourcePenalties=no').returncode == 0: conf.write_text(conf.read_text() + 'PerSourcePenalties no\n', newline='\n')
    log = open(T / f'{name}.log', 'w')
    # sshd's helpers live in another folder and find the MSYS2 libraries only through the PATH.
    env = dict(os.environ, PATH=f"{MSYS / 'bin'}{os.pathsep}{os.environ['PATH']}") if WIN else None
    servers[name] = (subprocess.Popen([tool('sshd') if WIN else '/usr/sbin/sshd', '-D', '-e', '-f', posix(conf)], stdout=log, stderr=log, env=env), port)
    assert until(lambda: socket.create_connection(('127.0.0.1', port), 1).close() or True, 20), (T / f'{name}.log').read_text()
    return port
if not WIN: os.makedirs('/run/sshd', exist_ok=True)
A, B = sshd('a'), sshd('b')

# ---- the core and the window
E = dict(os.environ, USERPROFILE=str(home), HOME=str(home), PORT=str(free())); E.pop('SSH_AUTH_SOCK', None)
agent_up = False
if WIN:
    agent_up = run('powershell.exe', '-NoProfile', '-Command', 'Set-Service ssh-agent -StartupType Manual; Start-Service ssh-agent; (Get-Service ssh-agent).Status').stdout.strip() == 'Running'
    if agent_up: run('ssh-add', '-D')
else:
    import re
    out = run('ssh-agent', '-s').stdout; agent_up = True
    E['SSH_AUTH_SOCK'] = os.environ['SSH_AUTH_SOCK'] = re.search(r'SSH_AUTH_SOCK=([^;]+)', out).group(1); agent_pid = int(re.search(r'SSH_AGENT_PID=(\d+)', out).group(1))
dev = subprocess.Popen([DEV], env=E, stdout=subprocess.PIPE, stderr=open(T / 'err', 'w')); dev.stdout.readline()
class Quiet(http.server.SimpleHTTPRequestHandler):
    extensions_map = {**http.server.SimpleHTTPRequestHandler.extensions_map, '.js': 'text/javascript'}
    def log_message(self, *a): pass
web = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Quiet, directory=str(ROOT / 'ui'))); WEB = web.server_port
threading.Thread(target=web.serve_forever, daemon=True).start()

class Telnetd(socketserver.BaseRequestHandler):
    def handle(self):
        self.request.sendall(b'login-banner\r\n> '); got = b''
        while True:
            d = self.request.recv(100)
            if not d: return
            got += bytes(c for c in d if 31 < c < 127 or c == 13)
            if b'\r' in got: self.request.sendall(b'heard ' + got.split(b'\r')[0][-20:] + b'\r\n> '); got = b''
telnet = socketserver.ThreadingTCPServer(('127.0.0.1', 0), Telnetd); telnet.daemon_threads = True; threading.Thread(target=telnet.serve_forever, daemon=True).start()

shots = pathlib.Path(os.environ.get('SHOTS', T)); shots.mkdir(exist_ok=True)

def part(name, f):
    """One area. A crash in it is one failure; the rest still run."""
    print('PART ' + name, flush=True)
    try: f()
    except Exception as x:
        import traceback; traceback.print_exc(); ok(f'{name}: ran to the end', False, x)


def cleanup():
    dev.kill()
    for pr, _ in servers.values(): pr.kill()
    if agent_up:
        if WIN: run('ssh-add', '-D')
        else:
            try: os.kill(agent_pid, 15)
            except OSError: pass
atexit.register(cleanup)

pw = sync_playwright().start(); br = pw.chromium.launch()
g = br.new_context(viewport=dict(width=1180, height=740)).new_page(); errs = []
g.on('pageerror', lambda e: errs.append(str(e)))
g.on('console', lambda m: errs.append(m.text) if m.type == 'error' else None)
g.goto(f'http://127.0.0.1:{WEB}/?port={E["PORT"]}'); g.wait_for_function('window.ui')

def api(cmd, a={}):
    return g.evaluate("async ([c,a])=>{const m=await import('/api.js');try{return {ok:await m.api(c,a)}}catch(e){return {err:String(e)}}}", [cmd, a])
def call(cmd, a={}):
    r = api(cmd, a)
    if 'err' in r: raise RuntimeError(f'{cmd}: {r["err"]}')
    return r.get('ok')
def later(cmd, a):
    """A call that waits for a question to be answered."""
    g.evaluate("async ([c,a])=>{const m=await import('/api.js'); window.pending=m.api(c,a).then(v=>({ok:v}),e=>({err:String(e)}))}", [cmd, a])
    return lambda: g.evaluate('()=>window.pending')
def answer():
    """Trusts a new server when asked."""
    if g.is_visible('#sheet #ok') and 'First time' in g.inner_text('#sheet'): g.click('#sheet #ok')
def sheet(): return g.inner_text('#sheet') if g.is_visible('#sheet') else ''
text = lambda i: g.evaluate('i=>ui.text(i)', i)
def see(i, t, s=40):
    end = time.time() + s
    while time.time() < end:
        answer()
        if t in text(i): return True
        time.sleep(.2)
    print('   screen:', text(i).strip()[-700:], '| sheet:', sheet()[:200]); return False
send = lambda i, line: g.evaluate("async ([i,d])=>{const m=await import('/api.js');m.quick('input',{id:i,d})}", [i, line + '\r'])
def connect(h, wait=True):
    i = g.evaluate('h=>ui.connect(h).id', h)
    def ready():   # what is typed before the shell is there is thrown away
        answer(); return g.evaluate('i=>ui.panes.get(i)?.ready===true', i)
    if wait and not until(ready, 40): print('   not ready:', text(i).strip()[-500:], '| sheet:', sheet()[:200])
    return i
def use(extra=()):
    """Saves the server list and lets the window read it."""
    call('save', {'sheet': 'Hosts', 'rows': HOSTS + list(extra)}); g.reload(); g.wait_for_function('window.ui'); time.sleep(.4)
def close_all():
    for _ in range(30):
        if not g.evaluate('()=>ui.panes.size'): return
        g.evaluate("()=>window.uiEvent({ev:'menu',id:'close'})"); time.sleep(.1)
        if g.is_visible('#sheet .warn'): g.click('#sheet .warn')
FID = [900]
def files(h):
    FID[0] += 1; later('open', {'id': FID[0], 'files': True, 'host': h})
    r = {}
    def done():
        answer(); r['v'] = g.evaluate('()=>Promise.race([window.pending, new Promise(y=>setTimeout(()=>y(null),100))])'); return r['v'] is not None
    assert until(done, 40), 'no answer to open'
    assert 'err' not in r['v'], r['v']
    return FID[0]

def host(id, port=None, **k): return {'id': id, 'name': id, 'address': '127.0.0.1', 'port': str(port or A), 'user': USER, 'key': '~/.ssh/plain', **k}
HOSTS = [host('box'), host('far', B, jump='box'), host('typed', B, jump=f'{USER}@127.0.0.1:{A}'), host('locked', key='~/.ssh/locked'), host('rsa', key='~/.ssh/rsa'),
         host('agentonly', key='', forward='yes'), host('scp', files='scp'), host('start', after='echo after-$((6*7))', env='HATCH_VAR=from-settings'),
         host('gone', port=free()), {'id': 'tn', 'name': 'tn', 'address': '127.0.0.1', 'port': str(telnet.server_address[1]), 'proto': 'telnet'}]
d = call('init')
use()

def finish(shot):
    """The last checks, what went wrong if anything did, and the exit code."""
    try:
        g.screenshot(path=str(shots / shot))
        ok('no errors in the window', not errs, errs[:4])
        br.close(); pw.stop()
    except Exception as x: ok('the window still answers at the end', False, x)
    cleanup(); atexit.unregister(cleanup)
    err = (T / 'err').read_text(errors='replace')
    if err: print(err[-3000:])
    ok('the core did not panic', 'panicked at' not in err, err[-1500:])
    if fails:
        for n in servers: print(f'--- sshd {n}\n' + (T / f'{n}.log').read_text(errors='replace')[-2500:])
    print(CNT, 'checks,', fails, 'failed')
    sys.exit(1 if fails else 0)
