# Pressure tests: many terminals, floods of output, thousands of files, hundreds of tunnelled connections, a line
# that is cut mid transfer, and a long server list. After each, nothing may be left open.
# Run on a throwaway machine after the test build: python tests/stress.py
from sshd_harness import *
import sshd_harness as H
import concurrent.futures as cf, re

def P(p): return posix(p)

class Line:
    """A network line to server A that the test can cut."""
    def __init__(s):
        s.socks = []; s.cut_after = None; s.sent = 0; s.l = socket.socket(); s.l.bind(('127.0.0.1', 0)); s.l.listen(200); s.port = s.l.getsockname()[1]
        threading.Thread(target=s.accept, daemon=True).start()
    def accept(s):
        while True:
            c, _ = s.l.accept(); d = socket.create_connection(('127.0.0.1', A)); s.socks += [c, d]
            for a, b in ((c, d), (d, c)): threading.Thread(target=s.pipe, args=(a, b), daemon=True).start()
    def pipe(s, a, b):
        try:
            while x := a.recv(65536):
                b.sendall(x); s.sent += len(x)
                if s.cut_after is not None and s.sent > s.cut_after: s.cut()
        except OSError: pass
        for x in (a, b):
            try: x.close()
            except OSError: pass
    def cut(s):
        s.cut_after = None
        for x in s.socks:
            try: x.shutdown(socket.SHUT_RDWR)
            except OSError: pass
        s.socks.clear()
line = Line()

def open_to(port):
    """Connections open from the core to a server, seen from outside."""
    out = run('netstat', '-an').stdout if WIN or shutil.which('netstat') else None
    if out is not None: return sum(1 for l in out.splitlines() if 'ESTAB' in l and l.split()[-2].endswith(f':{port}'))
    return sum(1 for l in open('/proc/net/tcp').read().splitlines()[1:] if l.split()[3] == '01' and int(l.split()[2].split(':')[1], 16) == port)
def quiet(what):
    ok(f'{what}: no connection is left open', until(lambda: open_to(A) == 0 and open_to(B) == 0, 30), (open_to(A), open_to(B)))
ready = lambda ids: g.evaluate('ids=>ids.filter(i=>ui.panes.get(i)?.ready===true).length', ids)

def many_terminals():
    ids = g.evaluate("()=>{const a=[]; for(let i=0;i<30;i++) a.push(ui.connect('box').id); return a}")
    def all_up(): answer(); return ready(ids) == len(ids)
    ok('30 terminals opened at once all get a shell', until(all_up, 90), f'{ready(ids)} of 30; ' + str([text(i)[-200:] for i in ids if not g.evaluate('i=>ui.panes.get(i)?.ready===true', i)][:2]))
    for n, i in enumerate(ids): send(i, f'echo t-$(({n}+1000))')
    missing = [n for n, i in enumerate(ids) if not see(i, f't-{n+1000}', 30)]
    ok('and each answers for itself', not missing, missing)
    close_all(); ok('all close', g.evaluate('()=>ui.panes.size') == 0); quiet('30 terminals')

def open_and_close():
    for n in range(60):
        g.evaluate("([h,w])=>{const p=ui.connect(h); if(w<0) return; return new Promise(y=>setTimeout(y,w))}", ['far' if n % 3 == 0 else 'box', (n % 7) * 40 - 40])
        answer(); close_all()
    ok('60 terminals closed at every moment of connecting leave none', g.evaluate('()=>ui.panes.size') == 0)
    i = connect('far'); send(i, 'echo still-$((2+2))'); ok('and the next one works', see(i, 'still-4'), [l for s in servers for l in (T / f'{s}.log').read_text(errors='replace').splitlines() if re.search('drop|penalt|MaxStartups|refus', l, re.I)][-6:]); close_all(); quiet('open and close')

def flood():
    i = connect('box'); t = time.time()
    send(i, 'head -c 50000000 /dev/zero | tr "\\0" x | fold -w 100; echo flood-$((3+4))')
    ok('50 MB of output arrives', see(i, 'flood-7', 180), f'after {time.time()-t:.0f}s')
    print(f'   50 MB took {time.time()-t:.1f}s')
    send(i, 'yes noise'); time.sleep(3); g.evaluate("async i=>{const m=await import('/api.js');m.quick('input',{id:i,d:'\\x03'})}", i); time.sleep(2)
    send(i, 'echo after-$((5+5))'); ok('an endless flood is stopped by Ctrl+C', see(i, 'after-10', 30))
    a = time.time(); g.evaluate('()=>1'); ok('and the window still answers at once', time.time() - a < 2)
    ids = [i] + [connect('box') for _ in range(5)]
    for x in ids: send(x, 'head -c 3000000 /dev/zero | tr "\\0" y | fold -w 80; echo both-$((6+6))')
    ok('six terminals flooding together all finish', all(see(x, 'both-12', 120) for x in ids))
    close_all(); quiet('floods')

def many_files():
    src = home / 'small'; (src / 'sub').mkdir(parents=True); want = {}
    count = 500 if WIN else 2000   # the Windows test server is many times slower per file
    for n in range(count): p = src / ('sub' if n % 2 else '.') / f'f{n}'; p.write_bytes(f'file {n}\n'.encode() * (n % 20)); want[str(p.relative_to(src))] = p.read_bytes()
    for h in ('box', 'scp'):
        fid = files(h); to = srv / 'a' / f'small-{h}'; to.mkdir(); t = time.time()
        call('upload', {'id': fid, 'path': P(to), 'files': [d['home'] + '/small'], 'job': 31})
        print(f'   {h}: {count} files up {time.time()-t:.1f}s'); t = time.time()
        have = {str(p.relative_to(to / 'small')): p.read_bytes() for p in (to / 'small').rglob('*') if p.is_file()}
        ok(f'{h}: {count} small files go up whole', have == want, (len(have), len(want)))
        call('download', {'id': fid, 'files': [P(to / 'small')], 'to': d['home'] + f'/back-{h}', 'job': 32}); print(f'   {h}: down {time.time()-t:.1f}s')
        back = home / f'back-{h}' / 'small'; have = {str(p.relative_to(back)): p.read_bytes() for p in back.rglob('*') if p.is_file()}
        ok(f'{h}: and come back the same', have == want, (len(have), len(want)))
        ok(f'{h}: the list shows a folder of {count // 2}', len(call('ls', {'id': fid, 'path': P(to / 'small/sub')})['files']) == count // 2)
        call('close', {'id': fid})
    # The same files with OpenSSH's own client, to tell what the test server costs from what Hatch costs.
    to = srv / 'a/own'; to.mkdir(); (T / 'batch').write_text(f'put -r {posix(src)} {posix(to)}/small\n', newline='\n'); t = time.time()
    r = run(tool('sftp') if WIN else 'sftp', '-q', '-b', posix(T / 'batch'), '-P', str(A), '-i', posix(home / '.ssh/plain'), '-o', 'StrictHostKeyChecking=no', '-o', 'UserKnownHostsFile=/dev/null', f'{USER}@127.0.0.1')
    print(f"   OpenSSH's sftp: {count} files up {time.time()-t:.1f}s (exit {r.returncode}) {r.stderr[-200:]}")
    g.reload(); g.wait_for_function('window.ui'); time.sleep(.4)

def tunnels():
    body = os.urandom(1_000_000); (srv / 'a/blob').write_bytes(body)
    blobs = http.server.ThreadingHTTPServer.__new__(http.server.ThreadingHTTPServer); http.server.ThreadingHTTPServer.request_queue_size = 256
    blobs.__init__(('127.0.0.1', 0), functools.partial(Quiet, directory=str(srv / 'a'))); threading.Thread(target=blobs.serve_forever, daemon=True).start()
    L, S = free(), free()
    t1 = {'id': 'l', 'name': 'l', 'host': 'box', 'kind': 'Local', 'local': str(L), 'target': f'127.0.0.1:{blobs.server_port}'}
    t2 = {'id': 's', 'name': 's', 'host': 'box', 'kind': 'SOCKS', 'local': str(S), 'target': ''}
    call('save', {'sheet': 'Tunnels', 'rows': [t1, t2]})
    def on(t, v):
        w = later('tunnel', {'tunnel': t, 'on': v})
        def done(): answer(); return g.evaluate('()=>Promise.race([window.pending, new Promise(y=>setTimeout(()=>y(null),100))])') is not None
        assert until(done, 30); r = w(); assert 'err' not in r, r
    on('l', True); on('s', True)
    def direct(_):
        try: return urllib.request.urlopen(f'http://127.0.0.1:{L}/blob', timeout=60).read() == body
        except Exception as x: return repr(x)
    def socks(_):
        try:
            c = socket.create_connection(('127.0.0.1', S), 60); c.settimeout(60)
            c.sendall(b'\x05\x01\x00'); assert c.recv(2) == b'\x05\x00'
            c.sendall(b'\x05\x01\x00\x01' + socket.inet_aton('127.0.0.1') + blobs.server_port.to_bytes(2, 'big')); assert c.recv(10)[1] == 0
            c.sendall(b'GET /blob HTTP/1.0\r\n\r\n'); got = b''
            while x := c.recv(65536): got += x
            c.close(); return got.split(b'\r\n\r\n', 1)[1] == body
        except Exception as x: return repr(x)
    for name, f in (('forwarded', direct), ('SOCKS', socks)):
        with cf.ThreadPoolExecutor(100) as ex: got = list(ex.map(f, range(200)))
        bad = [x for x in got if x is not True]
        ok(f'200 {name} connections of 1 MB, 100 at a time, all arrive whole', not bad, (len(bad), bad[:3]))
    # Clients that give up half way, and ones that send rubbish.
    for n in range(100):
        c = socket.create_connection(('127.0.0.1', S if n % 2 else L), 10); c.sendall(os.urandom(n % 40) if n % 4 else b'\x05\x01\x00'); c.close()
    ok('and after 100 broken clients they still work', direct(0) is True and socks(0) is True)
    for n in range(20): on('l', False); on('l', True)
    ok('switched off and on 20 times in a row, it works', direct(0) is True)
    on('l', False); on('s', False); blobs.shutdown(); quiet('tunnels')

def cut_line():
    use([host('line', line.port)])
    big = home / 'big.bin'; big.write_bytes(os.urandom(40_000_000)); here = d['home'] + '/big.bin'
    to = srv / 'a/cut'; to.mkdir(); fid = files('line')
    line.sent = 0; line.cut_after = 10_000_000
    r = api('upload', {'id': fid, 'path': P(to), 'files': [here], 'job': 41})
    ok('a line cut during an upload is an error', 'err' in r, r)
    ok('and no short file takes the real name', not (to / 'big.bin').exists(), os.listdir(to))
    call('close', {'id': fid}); fid = files('line'); line.sent = 0
    call('upload', {'id': fid, 'path': P(to), 'files': [here], 'job': 41, 'resume': True})
    ok('resumed, it arrives whole', digest(to / 'big.bin') == digest(big))
    ok('without sending the first part again', line.sent < 38_000_000, line.sent)
    ok('and no part file stays', os.listdir(to) == ['big.bin'], os.listdir(to))
    got = home / 'Downloads'; line.sent = 0; line.cut_after = 10_000_000
    r = api('download', {'id': fid, 'files': [P(to / 'big.bin')], 'to': '', 'job': 42})
    ok('a line cut during a download is an error', 'err' in r, r)
    ok('and no short file takes the real name', not (got / 'big.bin').exists(), os.listdir(got) if got.exists() else [])
    call('close', {'id': fid}); fid = files('line')
    call('download', {'id': fid, 'files': [P(to / 'big.bin')], 'to': '', 'job': 42, 'resume': True})
    ok('resumed, it comes down whole', digest(got / 'big.bin') == digest(big), os.listdir(got))
    ok('and no part file stays', [f for f in os.listdir(got) if f.startswith('big')] == ['big.bin'], os.listdir(got))
    call('close', {'id': fid}); g.reload(); g.wait_for_function('window.ui'); time.sleep(.4)
    # A terminal on a cut line says so, and can connect again.
    i = connect('line'); line.cut()
    ok('a cut terminal says the connection ended', until(lambda: not g.evaluate('i=>ui.panes.get(i)?.live', i) or 'isconnect' in text(i) or 'onnection' in text(i), 30), text(i)[-300:])
    close_all(); i = connect('line'); send(i, 'echo back-$((8+8))'); ok('and a new one connects', see(i, 'back-16')); close_all()
    ok('nothing is left on the line', until(lambda: open_to(A) == 0, 30), open_to(A))
    use()

def run_many():
    ids = ['box', 'far', 'scp', 'rsa', 'gone']; bad = []
    g.evaluate("async()=>{const m=await import('/api.js'); window.got=[]; m.listen(()=>{}, e=>{ if(e.ev==='many') window.got.push(e) })}")
    for n in range(20):
        g.evaluate('()=>window.got=[]'); call('many', {'hosts': ids, 'cmd': f'echo run-{n}', 'run': n, 'root': False})
        until(lambda: g.evaluate('()=>window.got.length') >= len(ids), 30)
        got = {e['host']: (e['code'], e['out']) for e in g.evaluate('()=>window.got')}
        bad += [(n, h, got.get(h)) for h in ids if h != 'gone' and got.get(h) != (0, f'run-{n}')] + ([] if got.get('gone', (0,))[0] == -1 else [(n, 'gone', got.get('gone'))])
    ok('20 runs on 5 servers, one of them down, all report right', not bad, bad[:4])
    g.reload(); g.wait_for_function('window.ui'); time.sleep(.4); quiet('run on many')

def long_list():
    rows = [{'id': f'n{i}', 'name': f'node-{i:04}', 'address': f'10.{i//250}.{i%250}.1', 'port': '22', 'user': 'ops', 'group': f'g{i%12}'} for i in range(2000)]
    t = time.time(); call('save', {'sheet': 'Hosts', 'rows': rows}); saved = time.time() - t; t = time.time(); got = call('init')['Hosts']; read = time.time() - t
    print(f'   2000 servers: saved in {saved:.2f}s, read in {read:.2f}s')
    ok('2000 servers are saved and read back', [r['name'] for r in got] == [r['name'] for r in rows] and saved < 5 and read < 5, (saved, read, len(got)))
    g.reload(); g.wait_for_function('window.ui'); t = time.time(); g.evaluate("()=>ui.lib('servers')"); g.wait_for_selector('#hq'); g.fill('#hq', 'node-1999')
    ok('and shown and searched without a long wait', until(lambda: 'node-1999' in g.inner_text('#sl'), 10) and time.time() - t < 8, f'{time.time()-t:.1f}s')
    g.fill('#hq', ''); use()

part('many terminals', many_terminals)
part('open and close', open_and_close)
part('floods of output', flood)
part('thousands of files', many_files)
part('tunnels under load', tunnels)
part('a cut line', cut_line)
part('run on many, again and again', run_many)
part('a long server list', long_list)
finish('stress.png')
