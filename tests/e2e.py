# End to end: whole tasks done the way a person does them, by clicking and typing in the window, against real
# OpenSSH servers. It starts from an empty server list and ends by restarting the app and finding everything there.
# Run on a throwaway machine after the test build: python tests/e2e.py
from sshd_harness import *
import sshd_harness as H

# The one thing put there before the start: a usual key, for the server that is only typed, never saved.
shutil.copy(home / '.ssh/plain', home / '.ssh/id_ed25519'); shutil.copy(home / '.ssh/plain.pub', home / '.ssh/id_ed25519.pub')
call('save', {'sheet': 'Hosts', 'rows': []}); g.reload(); g.wait_for_function('window.ui'); time.sleep(.4)

cur = lambda: g.evaluate('()=>ui.active?.id')
live = lambda: g.evaluate('()=>ui.active?.ready===true')
def lib(k): g.evaluate('k=>ui.lib(k)', k); time.sleep(.3)
def srow(name): return g.locator('.srv').filter(has=g.locator(f'b:text-is("{name}")')).first
def menu(row, item): row.click(button='right'); g.locator('#menu button').filter(has_text=item).first.click()
def saved(sheet): return call('init')[sheet]
def trusted():
    """Waits for the shell, saying yes to a server seen for the first time."""
    def ready(): answer(); return live()
    return until(ready, 40)

def add_server():
    lib('servers'); g.click('#ns'); g.fill('#ha', '127.0.0.1'); g.fill('#hp', str(A)); g.fill('#hn', 'first')
    g.click('#has [data-v=key]'); g.fill('#hu', USER); g.fill('#hk', '~/.ssh/plain'); g.click('#sheet #go')
    ok('a server added in the form connects', trusted(), sheet())
    send(cur(), 'echo e2e-$((6*7))'); ok('and runs a command', see(cur(), 'e2e-42'))
    ok('it is saved in the list', [h['name'] for h in saved('Hosts')] == ['first'], saved('Hosts'))

def edit_files():
    base = srv / 'a/site'; base.mkdir(); (base / 'app.conf').write_text('port = 80\nname = old\n')
    g.click('#tools [data-t=dir]'); g.wait_for_selector('#pi'); time.sleep(.5); g.fill('#pi', posix(base)); g.press('#pi', 'Enter')
    row = g.locator('#fp .file').filter(has_text='app.conf'); ok('the file list shows the folder', until(lambda: row.count() == 1), g.inner_text('#fp')[:300])
    row.dblclick(); g.wait_for_selector('#sheet textarea'); ok('the editor opens the file', g.input_value('#tx') == 'port = 80\nname = old\n')
    g.fill('#tx', 'port = 8080\nname = new\n'); g.click('#sheet #ok')
    ok('saving writes it to the server', until(lambda: (base / 'app.conf').read_text() == 'port = 8080\nname = new\n'), (base / 'app.conf').read_text())
    row.click(); g.click('#delf'); ok('delete asks first', until(lambda: 'app.conf' in sheet()) and (base / 'app.conf').exists(), sheet())
    g.click('#sheet .warn'); ok('and then deletes', until(lambda: not (base / 'app.conf').exists()))
    g.click('#tools [data-t=dir]'); close_all()

def tunnel():
    L = free(); lib('tunnel'); g.fill('#ta', str(L)); g.fill('#tb2', f'127.0.0.1:{WEB}'); g.fill('#tn', 'web'); g.click('#tadd')
    page = lambda: b'<title>Hatch</title>' in urllib.request.urlopen(f'http://127.0.0.1:{L}/', timeout=15).read()
    def up(): answer(); return page()
    ok('a tunnel made in the form carries a request', until(up, 40), g.inner_text('#lb')[:300])
    g.locator('#lb input.sw').first.click()
    def shut():
        try: socket.create_connection(('127.0.0.1', L), 2).close(); return False
        except OSError: return True
    ok('switching it off closes the port', until(shut, 20))
    g.locator('#lb input.sw').first.click(); ok('and on again opens it', until(page, 30))
    g.locator('#lb [data-d]').first.click(); g.click('#sheet #ok'); ok('removing it closes the port and forgets it', until(shut, 20) and until(lambda: saved('Tunnels') == []), saved('Tunnels'))

def snippet():
    lib('snip'); g.fill('#sc', 'echo hello-{who} && echo {who}-done'); g.fill('#sn', 'greet'); g.click('#sadd')
    ok('a snippet is saved', until(lambda: [s['command'] for s in saved('Snippets') if s['name'] == 'greet'] == ['echo hello-{who} && echo {who}-done']), saved('Snippets'))
    lib('servers'); srow('first').dblclick(); trusted(); i = cur()
    g.click('#tools [data-t=snip]'); g.wait_for_timeout(400)
    g.get_by_text('greet').first.click()
    g.wait_for_selector('#sheet [data-n=who]'); g.fill('#sheet [data-n=who]', 'it’s "you" & me'); g.click('#sheet #ok')
    ok('it asks for the blank and runs it, quoted for the shell', see(i, 'hello-it’s "you" & me') and see(i, 'it’s "you" & me-done'))
    close_all()

def jump_host():
    lib('servers'); g.click('#ns'); g.check('#jo'); g.click('#js [data-v=list]'); g.select_option('#hj', 'first')
    g.fill('#ha', '127.0.0.1'); g.fill('#hp', str(B)); g.fill('#hn', 'behind'); g.fill('#hg', 'Lab')
    g.click('#has [data-v=key]'); g.fill('#hu', USER); g.fill('#hk', '~/.ssh/plain'); g.click('#sheet #go')
    ok('a server behind a jump host, set in the form, connects', trusted(), sheet())
    send(cur(), 'echo p=$(echo $SSH_CONNECTION | cut -d" " -f4)'); ok('to the second server', see(cur(), f'p={B}')); close_all()

def several_terminals():
    lib('servers'); srow('first').dblclick(); trusted()
    g.click('#tools [data-t=right]'); ok('split right opens a second terminal', until(lambda: g.evaluate('()=>ui.panes.size') == 2) and trusted())
    g.click('#tools [data-t=down]'); ok('and split down a third', until(lambda: g.evaluate('()=>ui.panes.size') == 3) and trusted())
    ids = g.evaluate('()=>[...ui.panes.keys()]'); g.click('#tools [data-t=all]'); g.click('.pane.on .tt'); time.sleep(.3)
    g.keyboard.type('echo all-$((20+3))'); g.keyboard.press('Enter'); ok('typing goes to all three', all(see(i, 'all-23', 20) for i in ids))
    g.click('#tools [data-t=all]'); g.click('.pane.on .tt'); g.keyboard.type('echo one-$((20+4))'); g.keyboard.press('Enter'); time.sleep(1)
    ok('and switched off, to one', sum('one-24' in text(i) for i in ids) == 1, [text(i)[-80:] for i in ids])
    close_all(); ok('all close', g.evaluate('()=>ui.panes.size') == 0)

def typed():
    lib('servers'); g.fill('#hq', f'ssh -p {A} {USER}@127.0.0.1'); g.press('#hq', 'Enter')
    ok('"ssh -p port user@host" typed in the search box connects', trusted(), sheet())
    send(cur(), 'echo quick-$((1+2))'); ok('with the usual key', see(cur(), 'quick-3')); close_all()
    ok('and saves nothing', len(saved('Hosts')) == 2, saved('Hosts'))

def manage():
    lib('servers'); menu(srow('behind'), 'Edit'); g.fill('#hn', 'renamed'); g.click('#sheet #ok')
    ok('a server is renamed in the form', until(lambda: sorted(h['name'] for h in saved('Hosts')) == ['first', 'renamed']), saved('Hosts'))
    menu(srow('renamed'), 'Duplicate'); g.wait_for_selector('#sheet #ok'); g.click('#sheet #ok')
    ok('duplicated', until(lambda: len(saved('Hosts')) == 3), saved('Hosts'))
    name = [h['name'] for h in saved('Hosts') if h['name'] not in ('first', 'renamed')][0]
    menu(srow(name), 'Delete'); g.wait_for_selector('#sheet .warn'); g.click('#sheet .warn')
    ok('and the copy deleted', until(lambda: sorted(h['name'] for h in saved('Hosts')) == ['first', 'renamed']), saved('Hosts'))

def restart():
    lib('snip'); before = {s: saved(s) for s in ('Hosts', 'Snippets', 'Tunnels')}
    H.dev.kill(); H.dev.wait()
    H.dev = subprocess.Popen([DEV], env=E, stdout=subprocess.PIPE, stderr=open(T / 'err', 'a')); H.dev.stdout.readline()
    errs.clear()   # the window loses its core for a moment
    g.reload(); g.wait_for_function('window.ui'); time.sleep(.5)
    ok('after a restart, servers, snippets and tunnels are all there', {s: saved(s) for s in before} == before, {s: saved(s) for s in before})
    lib('servers'); srow('renamed').dblclick(); ok('and the jump host still works', trusted(), sheet()); close_all()
    hits = call('log_find', {'q': 'e2e-42'})['hits']; ok('the log of the first session is still found', bool(hits), hits)

part('add a server and connect', add_server)
part('edit and delete files', edit_files)
part('a tunnel', tunnel)
part('a snippet with a blank', snippet)
part('a server behind a jump host', jump_host)
part('several terminals', several_terminals)
part('a typed server', typed)
part('rename, duplicate, delete', manage)
part('restart the app', restart)
finish('e2e.png')
