# Functional tests: what each feature does at its edges, against real OpenSSH servers. Awkward file names, the
# editor's rules, cut and cancelled transfers, snippets in a real shell, changed server keys and the saved data.
# Run on a throwaway machine after the test build: python tests/functional.py
from sshd_harness import *
import json, openpyxl

B_ = srv / 'a'
def P(p): return posix(p)
def err(cmd, a): return api(cmd, a).get('err', '')

def names(h):
    fid = files(h); base = B_ / f'names-{h}'; base.mkdir()
    odd = ['a b', 'é ✓ 漢 🦀', "it's", '$(touch PWNED)', '`touch PWNED`', 'semi;touch PWNED', 'a&b', '-rf', '--help', '.hidden', '#hash', '%s%n', '{x}', '[1]', 'x' * 200, ' lead', '~', '!bang', '=eq']
    if not WIN: odd += ['q"q', 'st*ar', 'qu?', 'back\\slash', 'pipe|x', 'less<more>', 'new\nline', 'tab\there', 'trail ', 'colon:x']
    for n in odd: (base / n).write_bytes(b'v ' + n.encode())
    listed = {f['name']: f for f in call('ls', {'id': fid, 'path': P(base)})['files']}
    ok(f'{h}: every awkward name is listed as it is', set(listed) == set(odd), (set(odd) - set(listed), set(listed) - set(odd)))
    bad = []
    for n in odd:
        at = P(base) + '/' + n
        try:
            assert call('read', {'id': fid, 'path': at})['text'] == 'v ' + n, 'read'
            call('write', {'id': fid, 'path': at, 'text': 'w'}); assert (base / n).read_bytes() == b'w', 'write'
            call('chmod', {'id': fid, 'path': at, 'mode': 0o640})
            call('rename', {'id': fid, 'path': at, 'to': P(base) + '/renamed'}); assert (base / 'renamed').exists() and not (base / n).exists(), 'rename'
            call('rename', {'id': fid, 'path': P(base) + '/renamed', 'to': at}); assert (base / n).read_bytes() == b'w', 'rename back'
        except Exception as x: bad.append((n[:30], str(x)[:150]))
    ok(f'{h}: and can be read, written, and renamed', not bad, bad)
    call('download', {'id': fid, 'files': [P(base)], 'to': '', 'job': 11}); got = home / 'Downloads' / base.name
    ok(f'{h}: all of them download, none lost', len(os.listdir(got)) == len(odd) and all(f.read_bytes() == b'w' for f in got.iterdir()), sorted(os.listdir(got)))
    shutil.rmtree(got)
    bad = []
    for n in odd:
        try: call('rm', {'id': fid, 'path': P(base) + '/' + n}); assert not os.path.lexists(base / n)
        except Exception as x: bad.append((n[:30], str(x)[:150]))
    ok(f'{h}: and each is deleted, nothing else', not bad and not list(base.iterdir()), (bad, list(base.iterdir())[:5]))
    ok(f'{h}: no name ran as a command', not list(T.rglob('PWNED')), list(T.rglob('PWNED')))
    call('close', {'id': fid})

def editor(h):
    fid = files(h); base = B_ / f'edit-{h}'; base.mkdir(); at = lambda n: P(base / n)
    (base / 'bin').write_bytes(b'ab\x00cd'); (base / 'latin').write_bytes(b'caf\xe9')
    ok(f'{h}: a binary file is not opened as text', 'not a text file' in err('read', {'id': fid, 'path': at('bin')}), err('read', {'id': fid, 'path': at('bin')}))
    ok(f'{h}: nor one that is not UTF-8', 'UTF-8' in err('read', {'id': fid, 'path': at('latin')}))
    (base / 'max').write_bytes(b'a' * (2 << 20)); (base / 'over').write_bytes(b'a' * ((2 << 20) + 1))
    ok(f'{h}: 2 MB opens', len(call('read', {'id': fid, 'path': at('max')})['text']) == 2 << 20)
    ok(f'{h}: one byte more does not', '2 MB' in err('read', {'id': fid, 'path': at('over')}))
    for name, body in (('empty', ''), ('crlf', 'a\r\nb\r\n'), ('bom', '\ufeffa\n'), ('noeol', 'a'), ('many', 'line\n' * 100_000)):
        call('write', {'id': fid, 'path': at(name), 'text': body, 'new': True})
        ok(f'{h}: "{name}" is kept byte for byte', (base / name).read_bytes() == body.encode() and call('read', {'id': fid, 'path': at(name)})['text'] == body)
    got = call('read', {'id': fid, 'path': at('noeol')}); (base / 'noeol').write_text('theirs'); os.utime(base / 'noeol', (1_600_000_000, 1_600_000_000))
    r = call('write', {'id': fid, 'path': at('noeol'), 'text': 'mine', 'time': got['time']})
    ok(f'{h}: a file changed by someone else is not overwritten', r.get('changed') and (base / 'noeol').read_text() == 'theirs', r)
    call('write', {'id': fid, 'path': at('noeol'), 'text': 'mine', 'time': got['time'], 'force': True}); ok(f'{h}: unless asked to', (base / 'noeol').read_text() == 'mine')
    call('write', {'id': fid, 'path': at('noeol'), 'text': 'long ' * 1000}); call('write', {'id': fid, 'path': at('noeol'), 'text': 's'})
    ok(f'{h}: a shorter text leaves no tail of the longer one', (base / 'noeol').read_bytes() == b's')
    ok(f'{h}: no working copy is left behind', sorted(os.listdir(base)) == sorted(['bin', 'latin', 'max', 'over', 'empty', 'crlf', 'bom', 'noeol', 'many']), os.listdir(base))
    ok(f'{h}: a missing file says so', 'does not exist' in err('read', {'id': fid, 'path': at('nope')}), err('read', {'id': fid, 'path': at('nope')}))
    ok(f'{h}: a folder cannot be read', 'folder' in err('read', {'id': fid, 'path': P(base)}), err('read', {'id': fid, 'path': P(base)}))
    (base / 'd').mkdir()
    ok(f'{h}: nor written over', err('write', {'id': fid, 'path': at('d'), 'text': 'x', 'force': True}) != '' and (base / 'd').is_dir())
    ok(f'{h}: rename never replaces', 'taken' in err('rename', {'id': fid, 'path': at('bom'), 'to': at('crlf')}) and (base / 'crlf').read_bytes() == b'a\r\nb\r\n')
    ok(f'{h}: a taken folder name is refused', err('mkdir', {'id': fid, 'path': at('d')}) != '')
    if not WIN:
        (base / 'target').write_text('old'); os.chmod(base / 'target', 0o751); os.symlink(base / 'target', base / 'link')
        call('write', {'id': fid, 'path': at('link'), 'text': 'new'})
        ok(f'{h}: saving through a link keeps the link and the mode', (base / 'link').is_symlink() and (base / 'target').read_text() == 'new' and os.stat(base / 'target').st_mode & 0o777 == 0o751)
        (base / 'keep').mkdir(); (base / 'keep/precious').write_text('p'); (base / 'del').mkdir(); os.symlink(base / 'keep', base / 'del/to-keep'); os.symlink('/nonexistent', base / 'del/dangling')
        call('rm', {'id': fid, 'path': at('del')}); ok(f'{h}: deleting a folder does not follow its links', not (base / 'del').exists() and (base / 'keep/precious').read_text() == 'p')
        os.symlink(base / 'keep', base / 'ld'); l = {f['name']: f for f in call('ls', {'id': fid, 'path': P(base)})['files']}
        ok(f'{h}: a link to a folder is listed as both', l['ld']['link'] and l['ld']['dir'], l['ld'])
        os.mkfifo(base / 'pipe'); waiting = later('read', {'id': fid, 'path': at('pipe')})
        r = g.evaluate('()=>Promise.race([window.pending, new Promise(y=>setTimeout(()=>y(null),10000))])')
        ok(f'{h}: opening a pipe in the editor is refused, not waited on for ever', r and 'regular file' in r.get('err', ''), r)
        if r is None:   # let go of the reader, so the rest can run
            with open(base / 'pipe', 'wb'): pass
        (base / 'pipes').mkdir(); os.mkfifo(base / 'pipes/p'); (base / 'pipes/f').write_text('f')
        call('download', {'id': fid, 'files': [at('pipes')], 'to': '', 'job': 12}); ok(f'{h}: nor a download of its folder', os.listdir(home / 'Downloads/pipes') == ['f'], os.listdir(home / 'Downloads/pipes'))
        shutil.rmtree(home / 'Downloads/pipes')
        waiting = later('download', {'id': fid, 'files': [at('pipe')], 'to': '', 'job': 13})
        r = g.evaluate('()=>Promise.race([window.pending, new Promise(y=>setTimeout(()=>y(null),10000))])')
        ok(f'{h}: downloading a pipe by itself ends, and makes no file', r is not None and not (home / 'Downloads/pipe').exists(), (r, os.listdir(home / 'Downloads')))
        if r is None:
            with open(base / 'pipe', 'wb'): pass
            waiting()
    call('close', {'id': fid})

def transfers(h):
    fid = files(h); base = B_ / f'move-{h}'; base.mkdir()
    big = home / f'big-{h}.bin'; big.write_bytes(os.urandom(60_000_000)); here = d['home'] + '/' + big.name
    # Cancelled half way: an error, and nothing half written is left.
    def start(cmd, a):
        g.evaluate("""async ([c,a])=>{const m=await import('/api.js'); window.seen=0; m.listen(()=>{}, e=>{ if(e.ev==='transfer') window.seen=e.done; if(e.ev==='ask') window.uiEvent(e) });
          window.pending=m.api(c,a).then(v=>({ok:v}),e=>({err:String(e)}))}""", [cmd, a])
    start('upload', {'id': fid, 'path': P(base), 'files': [here], 'job': 21})
    g.evaluate("async()=>{const m=await import('/api.js'); await m.api('stop',{job:21})}")
    r = g.evaluate('()=>window.pending')
    ok(f'{h}: a cancelled upload says so', 'Cancelled' in r.get('err', ''), r)
    ok(f'{h}: and leaves nothing on the server', until(lambda: not os.listdir(base), 15), os.listdir(base))
    start('download', {'id': fid, 'files': [P(base) + '/nothing'], 'to': '', 'job': 22}); r = g.evaluate('()=>window.pending')
    ok(f'{h}: a download of a file that is gone says so and makes no file', 'does not exist' in r.get('err', '') and not (home / 'Downloads/nothing').exists(), r)
    call('upload', {'id': fid, 'path': P(base), 'files': [here], 'job': 23})
    ok(f'{h}: 60 MB goes up whole', digest(base / big.name) == digest(big))
    start('download', {'id': fid, 'files': [P(base) + '/' + big.name], 'to': '', 'job': 24})
    g.evaluate("async()=>{const m=await import('/api.js'); await m.api('stop',{job:24})}")
    r = g.evaluate('()=>window.pending'); ok(f'{h}: a cancelled download leaves no half file', 'Cancelled' in r.get('err', '') and not [f for f in os.listdir(home / 'Downloads') if f.startswith(f'big-{h}')], (r, os.listdir(home / 'Downloads')))
    r = call('download', {'id': fid, 'files': [P(base) + '/' + big.name, P(base) + '/' + big.name], 'to': '', 'job': 25})
    ok(f'{h}: the same file twice comes down as two whole files', len(set(r)) == 2 and all(digest(home / 'Downloads' / x.split('/')[-1]) == digest(big) for x in r), r)
    for x in r: (home / 'Downloads' / x.split('/')[-1]).unlink()
    r = err('upload', {'id': fid, 'path': P(base), 'files': [d['home'] + '/not-there'], 'job': 26}); ok(f'{h}: uploading what is not there is an error', r != '', r)
    r = err('upload', {'id': fid, 'path': P(base / 'no/such/folder'), 'files': [here], 'job': 27}); ok(f'{h}: uploading into a missing folder is an error', r != '', r)
    call('close', {'id': fid}); g.reload(); g.wait_for_function('window.ui'); time.sleep(.3); big.unlink(); (base / big.name).unlink()

def keys():
    kh = home / '.ssh/known_hosts'
    i = connect('box'); close_all(); good = kh.read_text()
    other = ' '.join((home / '.ssh/plain.pub').read_text().split()[:2])
    kh.write_text(f'[127.0.0.1]:{A} {other}\n')
    use([host('again')])   # a server with no connection open, so the key is looked at again
    i = connect('again', False)
    ok('a server whose key changed is not trusted silently', until(lambda: 'changed' in (sheet() + text(i)).lower(), 30), (sheet(), text(i)))
    ok('and no shell opens', not g.evaluate('i=>ui.panes.get(i)?.ready===true', i))
    if g.is_visible('#sheet'): g.keyboard.press('Escape')
    time.sleep(.5); close_all()
    ok('cancelling keeps the old key', kh.read_text() == f'[127.0.0.1]:{A} {other}\n', kh.read_text())
    kh.write_text(good)
    use([host('badkey', key='~/.ssh/host'), host('nokey', key='~/.ssh/not-there'), host('noname', address='no-such-server.invalid')])
    for h, want in (('badkey', ('password', 'did not accept', 'refused', 'login')), ('nokey', ('not-there', 'key')), ('noname', ('Cannot find', 'reach'))):
        i = connect(h, False)
        ok(f'{h}: the reason is told', until(lambda: any(w.lower() in (text(i) + sheet()).lower() for w in want), 40), (text(i)[-300:], sheet()[:300]))
        if g.is_visible('#sheet'): g.keyboard.press('Escape')
        time.sleep(.3); close_all()
    use()

def snippets():
    i = connect('box'); out = srv / 'snip'; out.mkdir()
    values = ['plain', 'a b', "it's", '"q"', '$(touch PWNED)', '`touch PWNED`', '; touch PWNED', '| touch PWNED', '& touch PWNED', '\\', '$HOME', '!!', '*', 'é ✓', '-n', '> x', "'; touch PWNED; '", '\\"; touch PWNED; \\"', '#not a comment']
    forms = ['printf %s {v} > {f}', "printf %s '{v}' > {f}", 'printf %s "{v}" > {f}', 'printf %s "$(printf %s {v})" > {f}', 'X=1; printf %s {v} > {f} # {v}']
    lines, want = [], []
    for a, v in enumerate(values):
        for b_, form in enumerate(forms):
            if form.startswith('printf %s "$(') and v == '\\': continue
            f = P(out / f'{a}-{b_}')
            lines.append(g.evaluate('([c,o])=>ui.fillIn(c,o)', [form.replace('{f}', f), {'v': v}])); want.append((out / f'{a}-{b_}', v))
    (out / 'run.sh').write_text('\n'.join(lines) + '\necho done > ' + P(out / 'done') + '\n', newline='\n')
    send(i, f"cd '{P(out)}' && bash run.sh"); until(lambda: (out / 'done').exists(), 120)
    wrong = [(v, l[:80], p.read_bytes()[:60] if p.exists() else None) for (p, v), l in zip(want, lines) if not p.exists() or p.read_bytes() != v.encode()]
    ok(f'{len(lines)} filled snippets reach a real shell as typed', not wrong, wrong[:4])
    ok('and none of the values ran', not list(T.rglob('PWNED')), list(T.rglob('PWNED')))
    close_all()

def saved():
    x = home / 'data/hosts.xlsx'
    wb = openpyxl.load_workbook(x); ws = wb['Hosts']; head = [c.value for c in ws[1]]
    ws.append([{'name': 'by-hand', 'address': '127.0.0.1', 'port': A, 'user': USER, 'key': '~/.ssh/plain', 'group': '=1+1'}.get(h) for h in head]); ws.cell(1, len(head) + 1, 'my column'); ws.cell(2, len(head) + 1, 'mine'); time.sleep(1.1); wb.save(x)
    rows = call('init')['Hosts']; hand = [r for r in rows if r.get('name') == 'by-hand']
    ok('a server typed into the spreadsheet appears', len(hand) == 1 and hand[0].get('port') == str(A), hand)
    g.reload(); g.wait_for_function('window.ui'); time.sleep(.5)
    i = connect(hand[0]['id']); send(i, 'echo hand-$((1+1))'); ok('and connects', see(i, 'hand-2')); close_all()
    call('save', {'sheet': 'Hosts', 'rows': rows}); ok('the spreadsheet as it was before the save is kept beside it', x.with_name('hosts.backup.xlsx').is_file(), list(x.parent.iterdir())); wb = openpyxl.load_workbook(x); ws = wb['Hosts']; head = [c.value for c in ws[1]]
    ok('a column added by hand survives a save', 'my column' in head and ws.cell(2, head.index('my column') + 1).value == 'mine', head)
    before = len(call('init')['Hosts']); call('save', {'sheet': 'Hosts', 'rows': rows})
    time.sleep(1.1); x.write_bytes(b'not a spreadsheet'); r = api('init')
    ok('a damaged file while running is reported, the list kept', r.get('ok') and len(r['ok']['Hosts']) == before and r['ok'].get('trouble'), str(r)[:400])
    r = api('save', {'sheet': 'Hosts', 'rows': rows}); ok('and is not written over, so nothing in it is lost', 'readable' in r.get('err', '') and x.read_bytes() == b'not a spreadsheet', r)
    time.sleep(1.1); x.unlink(); ok('a deleted file leaves the list in place', len(call('init')['Hosts']) == before)
    call('save', {'sheet': 'Hosts', 'rows': rows}); ok('and the next save writes it back', len(openpyxl.load_workbook(x)['Hosts']['A']) == before + 1)
    use()

def strange_requests():
    bad = []
    for cmd, a in [('nope', {}), ('open', {'id': 0, 'host': 'box'}), ('open', {'id': 5, 'host': 'nobody'}), ('ls', {'id': 12345}), ('save', {'sheet': 'Nope', 'rows': []}), ('save', {'sheet': 'Hosts'}),
                   ('tunnel', {'tunnel': 'nobody', 'on': True}), ('close', {'id': 999}), ('link', {'host': 'box', 'url': 'file:///etc/passwd'}), ('log_read', {'id': '../../hosts'}), ('log_drop', {'id': '..'}),
                   ('many', {'hosts': 'box'}), ('copy', {'id': 999, 'to': 998, 'path': '/x', 'dir': '/'}), ('cwd', {'id': -1}), ('keygen', {'name': '../evil', 'kind': 'ed25519'}), ('keygen', {'name': 'plain', 'kind': 'ed25519'}),
                   ('kube', {'cluster': 'none', 'kind': 'pods'}), ('root', {'id': 4}), ('pop_seed', {'id': 4})]:
        r = api(cmd, a)
        if cmd in ('close', 'cwd'): continue
        if 'err' not in r: bad.append((cmd, a, r))
    ok('requests that make no sense are refused with an error', not bad, bad)
    ok('no key was written outside .ssh and no key was replaced', not (home / 'evil').exists() and (home / '.ssh/plain.pub').read_text().split()[2] == 'plain')
    ok('the core still answers', call('version'))

for h in ('box', 'scp'):
    part(f'awkward names ({h})', lambda h=h: names(h))
    part(f'editor rules ({h})', lambda h=h: editor(h))
    part(f'transfers ({h})', lambda h=h: transfers(h))
part('server keys and login errors', keys)
part('snippets in a real shell', snippets)
part('the saved spreadsheet', saved)
part('requests that make no sense', strange_requests)
finish('functional.png')
