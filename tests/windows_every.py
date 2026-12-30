# Presses every button, switch and box on every screen of the Windows window, one at a time, and reports script errors
# and controls with no name. Like every.py, but it needs no Linux users: the servers in the list are closed ports, and
# the live screens are a PowerShell terminal on this PC. Run after the test build: python tests/windows_every.py
import functools, http.server, os, pathlib, re, subprocess, sys, tempfile, threading, time
from playwright.sync_api import sync_playwright

WIN = os.name == 'nt'
ROOT = pathlib.Path(__file__).resolve().parent.parent
DEV = os.environ.get('DEVSERVER', str(ROOT / 'src-tauri/target/debug' / ('devserver.exe' if WIN else 'devserver')))
T = pathlib.Path(tempfile.mkdtemp(prefix='hatche.')).resolve(); home = T / 'home'
for d in (home / '.ssh', home / 'Downloads', home / 'work'): d.mkdir(parents=True)
(home / 'note.txt').write_text('a note\n')
E = dict(os.environ, USERPROFILE=str(home), HOME=str(home), PORT='2599'); E.pop('SSH_AUTH_SOCK', None)
dev = subprocess.Popen([DEV], env=E, stdout=subprocess.PIPE, stderr=open(T / 'err', 'w')); dev.stdout.readline()
class Quiet(http.server.SimpleHTTPRequestHandler):
    extensions_map = {**http.server.SimpleHTTPRequestHandler.extensions_map, '.js': 'text/javascript'}
    def log_message(self, *a): pass
web = http.server.ThreadingHTTPServer(('127.0.0.1', 2598), functools.partial(Quiet, directory=str(ROOT / 'ui')))
threading.Thread(target=web.serve_forever, daemon=True).start()

FIND = """()=>{const top=['#menu','#shade','#page'].map(s=>document.querySelector(s)).find(e=>e&&!e.hidden&&getComputedStyle(e).display!=='none');
  const seen=e=>{const r=e.getBoundingClientRect();if(!r.width||!r.height)return false;for(let n=e;n&&n!==document.body;n=n.parentElement){const s=getComputedStyle(n);if(s.visibility==='hidden'||s.display==='none')return false}return true};
  return [...(top||document.body).querySelectorAll('button,[role=button],input,select,textarea,summary,[data-h],[data-f],[data-z],[data-c]:not(#tb),[data-x]')].filter(e=>seen(e)&&!e.disabled&&!e.closest('.xterm')).map((e,i)=>{
    e.dataset.press=i; return {i,tag:e.tagName,type:e.type||'',name:(e.getAttribute('aria-label')||e.title||e.innerText||e.placeholder||e.closest('label,.line')?.innerText||'').trim().replace(/\\s+/g,' ').slice(0,40),html:e.outerHTML.slice(0,90)}})}"""

errs, nameless, broke, missed = [], {}, {}, {}; total = 0
try:
  with sync_playwright() as p:
    b = p.chromium.launch()
    c = b.new_context(viewport=dict(width=1180, height=740), permissions=['clipboard-read', 'clipboard-write'])
    g = c.new_page()
    g.on('pageerror', lambda e: errs.append(str(e)))
    g.on('console', lambda m: errs.append(m.text) if m.type == 'error' else None)
    g.on('popup', lambda w: w.close())

    def fresh():
        # The window itself never reloads (F5 and Ctrl+R are blocked), so the terminals are closed before this does.
        if g.url.startswith('http'): g.evaluate("async()=>{const m=await import('/api.js'); for(const id of window.ui?.panes.keys()??[]) await m.api('close',{id})}")
        g.goto('http://127.0.0.1:2598/?port=2599'); g.wait_for_function('window.ui'); time.sleep(.25)
    def call(cmd, a): g.evaluate("async ([c,a])=>{const m=await import('/api.js'); await m.api(c,a)}", [cmd, a])
    def saved():
        fresh()
        call('save', {'sheet': 'Hosts', 'rows': [{'id': f'h{i}', 'name': f'web-{i}', 'address': '127.0.0.1', 'port': '1', 'user': 'ops', 'group': ['Kubernetes', 'Production', 'Lab'][i]} for i in range(3)]})
        call('save', {'sheet': 'Logins', 'rows': [{'id': 'L1', 'name': 'ops login', 'user': 'ops', 'kind': 'password'}]})
        call('save', {'sheet': 'Snippets', 'rows': [{'id': 's1', 'name': 'greet', 'command': 'echo {word}'}]})
        call('save', {'sheet': 'Tunnels', 'rows': [{'id': 't1', 'name': 'web', 'host': 'h0', 'kind': 'Local', 'local': '2597', 'target': 'x:80'}]})
        call('save', {'sheet': 'Clusters', 'rows': [{'id': 'c1', 'name': 'lab', 'source': 'file', 'config': '~/none'}]})
        call('save', {'sheet': 'Settings', 'rows': []})
    lib = lambda k: lambda: g.evaluate('k=>ui.lib(k)', k)
    def terminal():
        g.evaluate("()=>ui.connect('local')"); g.wait_for_function(r"()=>ui.active?.live && /[$#>]\s*$/.test(ui.text().trimEnd())", timeout=30000); time.sleep(.3)
    def files():   # the window remembers whether the panel was open, and the shortcut only switches it
        terminal()
        if not g.is_visible('#fp'): g.keyboard.press('Control+Shift+B')
        g.wait_for_selector('#fp .file', timeout=15000); time.sleep(.6)
    def then(first, step):
        def go(): first(); step()
        return go
    click = lambda s, **k: lambda: g.locator(s).first.click(**k)
    row = lambda name: g.locator('#fp .file').filter(has_text=name).first
    SCREENS = [
        ('servers', lib('servers')), ('sftp', lib('sftp')), ('kube', lib('kube')), ('logins', lib('logins')), ('tunnel', lib('tunnel')), ('snip', lib('snip')),
        ('add server', then(lib('servers'), click('#ns'))), ('server menu', then(lib('servers'), click('.srv[data-h=h0]', button='right'))),
        ('edit server', then(then(lib('servers'), click('.srv[data-h=h0]', button='right')), lambda: g.locator('#menu button').filter(has_text='Edit').click())),
        ('defaults', then(lib('servers'), click('#df0'))), ('run on many', then(lib('servers'), click('#rm0'))), ('add login', then(lib('logins'), click('#nl'))), ('new key', then(lib('logins'), click('#nk'))),
        ('terminal', terminal), ('files', files), ('file menu', then(files, lambda: row('note.txt').click(button='right'))), ('folder menu', then(files, lambda: row('work').click(button='right'))),
        ('editor', then(files, lambda: (row('note.txt').dblclick(), g.wait_for_selector('#sheet textarea')))),
        ('find', then(terminal, lambda: g.keyboard.press('Control+Shift+F'))), ('palette', then(terminal, lambda: g.keyboard.press('Control+Shift+K'))),
        ('terminal menu', then(terminal, click('.pane.on .tt', button='right'))), ('tab menu', then(terminal, click('.tab', button='right'))),
        ('split', then(terminal, lambda: (g.keyboard.press('Control+Shift+Backslash'), time.sleep(1.5)))),
        *[(f'settings {k}', then(then(lib('servers'), click('#left [data-t=gear]')), click(f'#pn [data-g={k}]'))) for k in ('look', 'color', 'data', 'keys')],
    ]
    ONLY = os.environ.get('ONLY', '')
    for screen, setup in SCREENS:
        if ONLY and screen not in ONLY.split(','): continue
        def open_():
            saved(); fresh()
            # Terminals of the last press are still open in the core: each page starts clean.
            setup(); time.sleep(.3)
        try: open_(); items = g.evaluate(FIND)
        except Exception as x:
            missed[screen] = 'could not open: ' + str(x).splitlines()[0][:150]; print('   could not open', screen, str(x)[:1500], flush=True); continue
        done = set()
        for it in items[:90]:
            if not it['name']: nameless.setdefault(it['html'], screen)
            kind = (it['tag'], re.sub(r'\d+', '#', it['name']))
            if kind in done: continue
            done.add(kind)
            try:
                open_(); now = g.evaluate(FIND)
                same = [x for x in now if (x['tag'], x['name']) == (it['tag'], it['name'])]
                if not same: missed.setdefault(screen, []).append(it['name']); continue
                e = g.locator(f'[data-press="{same[0]["i"]}"]'); n = len(errs); total += 1
                if it['tag'] == 'SELECT':
                    vals = e.evaluate('e=>[...e.options].map(o=>o.value)'); len(vals) > 1 and e.select_option(vals[1] if e.input_value() == vals[0] else vals[0], timeout=2000)
                elif it['tag'] in ('INPUT', 'TEXTAREA') and it['type'] not in ('checkbox', 'radio', 'range', 'button', 'file'): e.click(timeout=2000); g.keyboard.type('1'); g.keyboard.press('Tab')
                else: e.click(timeout=2000)
                time.sleep(.3)
                if len(errs) > n: broke[f'{screen}: {it["name"]}'] = errs[n][:250]
            except Exception as x: missed.setdefault(screen, []).append(f'{it["name"]}: {str(x).splitlines()[0][:80]}')
        print(f'   {screen}: {len(items)} controls, {len(done)} kinds pressed', flush=True)
    b.close()
finally:
    dev.kill()

print('CONTROLS PRESSED', total)
for t, d in (('NO NAME', nameless), ('SCRIPT ERROR', broke), ('COULD NOT PRESS', missed)):
    for k, v in d.items(): print(f'   {t}  {k}  {v}')
bad = bool(nameless) + bool(broke) + any(str(v).startswith('could not open') for v in missed.values()) + (total < 100)
print('4 checks,', int(bad), 'failed')
sys.exit(1 if bad else 0)
