# The app's SSH side on Windows against real OpenSSH servers: keys, the shell, files over SFTP and SCP, jump hosts,
# tunnels, a proxy, the agent, telnet and logs. The servers are MSYS2's sshd (pacman -S openssh), run by this
# test as the logged in user on spare ports. On Linux it uses /usr/sbin/sshd (as root, on a throwaway machine), which
# is how to work on the test itself.
# Run: cargo build --no-default-features --features dev, then: python tests/windows_sshd.py
import functools, hashlib, http.server, os, pathlib, shutil, socket, socketserver, subprocess, sys, tempfile, threading, time, urllib.request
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
        'AllowAgentForwarding yes', 'PermitRootLogin yes', f'Subsystem sftp {"/usr/lib/ssh/sftp-server" if WIN else "internal-sftp"}', '']), newline='\n')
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

try:
  with sync_playwright() as p:
    br = p.chromium.launch()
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

    def terminal():
        i = connect('box'); send(i, 'echo sum=$((40+2))'); ok('a key file logs in and the shell answers', see(i, 'sum=42'))
        ok('the server is kept in known_hosts', f'[127.0.0.1]:{A} ssh-ed25519' in (home / '.ssh/known_hosts').read_text())
        send(i, f"mkdir -p '{posix(srv / 'a/with space é')}' && cd '{posix(srv / 'a/with space é')}'")
        ok('the folder of a server terminal is followed', until(lambda: g.evaluate('i=>ui.panes.get(i).cwd', i).endswith('/with space é')), g.evaluate('i=>ui.panes.get(i).cwd', i))
        send(i, "printf 'uni %s\\n' 'ü ✓ 漢'"); ok('unicode comes through', see(i, 'uni ü ✓ 漢'))
        g.set_viewport_size(dict(width=900, height=600)); time.sleep(1.2)
        size = g.evaluate('i=>{const t=ui.panes.get(i).term;return t.rows+" "+t.cols}', i); send(i, 'clear; stty size'); ok('a new window size reaches the server', see(i, size), size)
        g.set_viewport_size(dict(width=1180, height=740))
        send(i, 'exit'); ok('exit ends the terminal', until(lambda: not g.evaluate('i=>!!ui.panes.get(i)?.live', i)))
        close_all()
        i = connect('start'); ok('commands after login run', see(i, 'after-42')); send(i, 'echo var=$HATCH_VAR'); ok('environment variables of the server are set', see(i, 'var=from-settings')); close_all()
        i = connect('gone', False); ok('a closed port says so', until(lambda: 'refused' in (text(i) + g.inner_text('body')), 40), text(i)); close_all()
        i = connect('rsa'); send(i, 'echo rsa-$((1+1))'); ok('an RSA key logs in', see(i, 'rsa-2')); close_all()
        i = connect('locked', False); ok('a locked key asks for its passphrase', until(lambda: 'Unlock your key' in sheet() or answer()), sheet())
        ok('the question names the key, not its whole path', 'Unlock your key locked' in sheet(), sheet()[:200])
        g.fill('#sheet #pw', 'wrong'); g.click('#sheet #ok'); ok('a wrong passphrase asks again', until(lambda: 'Not accepted' in sheet()), sheet())
        g.fill('#sheet #pw', 'open sesame'); g.click('#sheet #ok'); until(lambda: g.evaluate('i=>ui.panes.get(i)?.ready===true', i)); send(i, 'echo unlocked-$((1+1))'); ok('and the right one logs in', see(i, 'unlocked-2')); close_all()

    def made_keys():
        for kind, name in (('ed25519', 'hatch_ed'), ('rsa', 'hatch_rsa')):
            made = call('keygen', {'name': name, 'kind': kind, 'phrase': ''}); allow(made['public'])
            use([host('made-' + kind, key='~/.ssh/' + name)])
            fid = files('made-' + kind); ok(f'a new {kind} key made by Hatch logs in to a real server', bool(call('ls', {'id': fid, 'path': '~'})['path'])); call('close', {'id': fid})
        use()

    def pasted():
        call('login', {'id': 'L1', 'key': (home / '.ssh/plain').read_text(), 'phrase': ''})
        call('save', {'sheet': 'Logins', 'rows': [{'id': 'L1', 'name': 'pasted', 'user': USER, 'kind': 'text'}]})
        use([host('paste', key='', login='L1')])
        fid = files('paste'); ok('a pasted key logs in', bool(call('ls', {'id': fid, 'path': '~'})['path'])); call('close', {'id': fid})
        ok('and the key is in no file', not any(b'PRIVATE KEY' in f.read_bytes() for f in (home / 'data').rglob('*') if f.is_file()))
        use()

    def sftp(h, label):
        fid = files(h); base = posix(srv / 'a' / label); call('mkdir', {'id': fid, 'path': base})
        ok(f'{label}: a new folder is listed', label in [f['name'] for f in call('ls', {'id': fid, 'path': posix(srv / "a")})['files']])
        note = base + '/a note é.txt'
        call('write', {'id': fid, 'path': note, 'text': 'one\ntwo\n', 'new': True})
        ok(f'{label}: a file is written and read', call('read', {'id': fid, 'path': note})['text'] == 'one\ntwo\n' and (srv / 'a' / label / 'a note é.txt').read_bytes() == b'one\ntwo\n')
        got = call('read', {'id': fid, 'path': note}); call('write', {'id': fid, 'path': note, 'text': 'three', 'time': got['time']})
        ok(f'{label}: saving again replaces it', (srv / 'a' / label / 'a note é.txt').read_text() == 'three')
        r = api('write', {'id': fid, 'path': note, 'text': 'x', 'new': True}); ok(f'{label}: a taken name is refused', 'taken' in r.get('err', ''), r)
        call('rename', {'id': fid, 'path': note, 'to': base + "/it's.txt"}); ok(f'{label}: renamed', (srv / 'a' / label / "it's.txt").exists())
        call('chmod', {'id': fid, 'path': base + "/it's.txt", 'mode': 0o600})
        up = home / f'up {label}'; (up / 'deep/er').mkdir(parents=True); (up / 'big.bin').write_bytes(os.urandom(20_000_000)); (up / 'deep/er/ünï code.txt').write_text('deep'); (up / 'empty').write_bytes(b'')
        here = d['home'] + f'/up {label}'
        call('upload', {'id': fid, 'path': base, 'files': [here], 'job': 1})
        at = srv / 'a' / label / f'up {label}'
        ok(f'{label}: a folder with 20 MB, empty and unicode files goes up whole', digest(at / 'big.bin') == digest(up / 'big.bin') and (at / 'deep/er/ünï code.txt').read_text() == 'deep' and (at / 'empty').exists(), list(at.rglob('*')))
        down = call('download', {'id': fid, 'files': [base + f'/up {label}'], 'to': '', 'job': 2})
        got = home / 'Downloads' / f'up {label}'
        ok(f'{label}: and comes down whole', digest(got / 'big.bin') == digest(up / 'big.bin') and (got / 'deep/er/ünï code.txt').read_text() == 'deep' and (got / 'empty').exists(), down)
        again = call('download', {'id': fid, 'files': [base + f'/up {label}'], 'to': '', 'job': 3}); ok(f'{label}: a second download keeps the first', again != down, again)
        if not WIN or True:
            bad = srv / 'a' / label / 'bad names'; bad.mkdir()
            call('write', {'id': fid, 'path': posix(bad) + '/log 10:30.txt', 'text': 'x', 'new': True}); call('write', {'id': fid, 'path': posix(bad) + '/con', 'text': 'y', 'new': True})
            call('download', {'id': fid, 'files': [posix(bad)], 'to': '', 'job': 4}); here2 = home / 'Downloads/bad names'
            names = sorted(os.listdir(here2)); ok(f'{label}: names Windows cannot hold still download', len(names) == 2 and all((here2 / n).stat().st_size == 1 for n in names), names)
        call('rm', {'id': fid, 'path': base}); ok(f'{label}: a folder is deleted with all in it', not (srv / 'a' / label).exists(), list((srv / 'a').rglob('*'))[:5])
        call('close', {'id': fid})

    def jumps():
        # A jump host typed as user@address has no key of its own: the agent's, or one of the usual ones.
        if agent_up: run('ssh-add', str(home / '.ssh/plain'))
        for h in ('far', 'typed'):
            i = connect(h); send(i, 'echo port=$(echo $SSH_CONNECTION | cut -d" " -f4)'); ok(f'{h}: through a jump host to the second server', see(i, f'port={B}')); close_all()
        a, b = files('box'), files('far')
        (srv / 'a/over.bin').write_bytes(os.urandom(3_000_000))
        call('copy', {'id': a, 'to': b, 'path': posix(srv / 'a/over.bin'), 'dir': posix(srv / 'b'), 'job': 7})
        ok('a file is copied from one server to another', (srv / 'b/over.bin').exists() and digest(srv / 'b/over.bin') == digest(srv / 'a/over.bin'))
        call('close', {'id': a}); call('close', {'id': b})
        if agent_up: run('ssh-add', '-D')

    def tunnels():
        L, R, S = free(), free(), free()
        call('save', {'sheet': 'Tunnels', 'rows': [{'id': 'l', 'name': 'l', 'host': 'box', 'kind': 'Local', 'local': str(L), 'target': f'127.0.0.1:{WEB}'},
            {'id': 'r', 'name': 'r', 'host': 'far', 'kind': 'Remote', 'local': str(R), 'target': f'127.0.0.1:{WEB}'}, {'id': 's', 'name': 's', 'host': 'box', 'kind': 'SOCKS', 'local': str(S), 'target': ''}]})
        fid = files('far')   # both servers are trusted before the switches are flicked
        for t in 'lrs': call('tunnel', {'tunnel': t, 'on': True})
        page = lambda port: b'<title>Hatch</title>' in urllib.request.urlopen(f'http://127.0.0.1:{port}/', timeout=20).read()
        ok('a local tunnel carries a request', page(L))
        ok('a remote tunnel through a jump host carries one back', page(R))
        def socks():
            s = socket.create_connection(('127.0.0.1', S), 20); s.sendall(b'\x05\x01\x00'); assert s.recv(2) == b'\x05\x00'
            s.sendall(b'\x05\x01\x00\x01\x7f\x00\x00\x01' + WEB.to_bytes(2, 'big')); assert s.recv(10)[1] == 0
            s.sendall(b'GET / HTTP/1.0\r\n\r\n'); got = b''
            while chunk := s.recv(65536): got += chunk
            return b'<title>Hatch</title>' in got
        ok('a SOCKS tunnel carries a request', socks())
        use([host('proxied', B, proxy=f'socks5://127.0.0.1:{S}')])
        i = connect('proxied'); send(i, 'echo via-$((2+2))'); ok('a server behind a SOCKS proxy is reached', see(i, 'via-4')); close_all()
        r = api('link', {'host': 'box', 'url': f'http://localhost:{WEB}/index.html'}); ok('a localhost link gets a tunnel', r.get('ok', {}).get('through') and page(int(r['ok']['url'].split(':')[2].split('/')[0])), r)
        call('unlink', {'host': 'box'})
        for t in 'lrs': call('tunnel', {'tunnel': t, 'on': False})
        def shut(port):
            try: socket.create_connection(('127.0.0.1', port), 2).close(); return False
            except OSError: return True
        ok('switched off, the ports are closed', until(lambda: shut(L) and shut(R) and shut(S), 20))
        call('close', {'id': fid}); use()

    def agent():
        if not agent_up: return ok('the ssh-agent of this machine runs', False)
        r = run('ssh-add', str(home / '.ssh/plain')); ok('ssh-add takes a key', r.returncode == 0, r.stderr)
        i = connect('agentonly'); send(i, 'echo agent-$((3+3))'); ok('logs in to a real server with the key from the agent', see(i, 'agent-6'))
        send(i, 'ssh-add -l'); ok('the agent is forwarded: the server sees the key', see(i, 'plain (ED25519)'))
        close_all(); run('ssh-add', '-D')

    def many_os():
        i = connect('box'); got = call('os', {'host': 'box'}); ok("the server's system is named", bool(got), got); close_all()
        # Listening in place of the window, which is read again afterwards.
        g.evaluate("async ()=>{const m=await import('/api.js'); window.many=[]; m.listen(()=>{}, e=>{ if(e.ev==='many') window.many.push(e) })}")
        # The jump host and a server behind it at once, a few times: the first to finish must not close the other's way.
        for n in range(5):
            call('many', {'hosts': ['box', 'far'], 'cmd': 'echo many-$((5+5))', 'run': n})
            if not until(lambda: g.evaluate('()=>window.many.length') == 2 * n + 2): break
            time.sleep(1.5)
        got = g.evaluate('()=>window.many')
        ok('a command runs on a jump host and the server behind it, five times over', len(got) == 10 and all(x['out'] == 'many-10' and x['code'] == 0 for x in got), got)
        g.reload(); g.wait_for_function('window.ui'); time.sleep(.4)

    def telnet_part():
        i = connect('tn', False); ok('telnet connects', see(i, 'login-banner')); send(i, 'hello'); ok('telnet carries what is typed', see(i, 'heard hello')); close_all()

    def logs():
        i = connect('box'); send(i, 'echo needle-$((100+23))'); see(i, 'needle-123'); close_all(); time.sleep(.5)
        hits = call('log_find', {'q': 'needle-123'})['hits']; ok('the session log is found by its text', bool(hits), hits)
        if hits:
            t = call('log_read', {'id': hits[0]['id']}); ok('and can be read', 'needle-123' in t, t[-200:])
            call('log_drop', {'id': hits[0]['id']}); ok('and deleted', hits[0]['id'] not in [x['id'] for x in call('logs')['logs']] if isinstance(call('logs'), dict) else hits[0]['id'] not in str(call('logs')))

    def ssh_config():
        (home / '.ssh/inc').mkdir(exist_ok=True)
        (home / '.ssh/inc/more').write_text('Host inc-one\n  HostName 10.1.1.1\n  User u\n')
        (home / '.ssh/config').write_text(f'Include inc/*\nHost cfg\n  HostName 127.0.0.1\n  Port {A}\n  User {USER}\n  IdentityFile ~/.ssh/plain\n  ProxyJump box\n')
        r = api('import'); rows = {x['name']: x for x in r.get('ok') or []}
        ok('~/.ssh/config with Include is read', set(rows) >= {'inc-one', 'cfg'}, r)
        c = rows.get('cfg', {}); ok('with port, key and jump host', (c.get('port'), c.get('jump')) == (str(A), 'box') and c.get('key', '').endswith('plain'), c)
        if c:
            use([dict(c, id='cfg')])
            fid = files('cfg'); ok('an imported server connects as written', bool(call('ls', {'id': fid, 'path': '~'})['path'])); call('close', {'id': fid})
            use()

    def lost():
        i = connect('box'); send(i, 'echo here-$((1+1))'); see(i, 'here-2')
        p_, port = servers['a']
        # The server's process for this session goes, as when it restarts.
        send(i, 'kill -9 $PPID')
        ok('a cut connection is reported', until(lambda: 'connection was lost' in text(i) or not g.evaluate('i=>ui.panes.get(i).live', i), 30), text(i))
        g.click('.pane.on .tt'); g.keyboard.press('Enter'); ok('Enter connects again', until(lambda: g.evaluate('i=>ui.panes.get(i).live', i)) and (send(i, 'echo back-$((4+4))') or see(i, 'back-8')))
        close_all()

    part('terminals and keys', terminal)
    part('keys made by Hatch', made_keys)
    part('pasted key', pasted)
    part('SFTP', lambda: sftp('box', 'sftp'))
    part('SCP', lambda: sftp('scp', 'scp'))
    part('jump hosts', jumps)
    part('tunnels and proxy', tunnels)
    part('ssh-agent', agent)
    part('many and system', many_os)
    part('telnet', telnet_part)
    part('session logs', logs)
    part('ssh config', ssh_config)
    part('lost connection', lost)
    g.screenshot(path=str(shots / 'win-3-sshd.png'))
    ok('no errors in the window', not errs, errs[:4])
    br.close()
except Exception as x:
    import traceback; traceback.print_exc(); ok('the test ran to the end', False, x)
finally:
    dev.kill()
    for pr, _ in servers.values(): pr.kill()
    if agent_up:
        if WIN: run('ssh-add', '-D')
        else: os.kill(agent_pid, 15)
    err = (T / 'err').read_text(errors='replace')
    if err: print(err[-1500:])
    if fails:
        for n in servers: print(f'--- sshd {n}\n' + (T / f'{n}.log').read_text(errors='replace')[-2500:])
    print(CNT, 'checks,', fails, 'failed')
    sys.exit(1 if fails else 0)
