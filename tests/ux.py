# The window itself: what the forms accept, what the keyboard does, what is on screen at small sizes and in every
# theme, whether text from the list is ever run as a page, and whether it stays well under rough use.
# Run on a throwaway machine after the test build: python tests/ux.py
from sshd_harness import *
import random, re

def lib(k): g.evaluate('k=>ui.lib(k)', k); time.sleep(.25)
def saved(s): return call('init')[s]
def open_sheet(): return g.is_visible('#sheet')
def esc():
    for _ in range(3):
        if not (open_sheet() or g.is_visible('#menu')): return
        g.keyboard.press('Escape'); time.sleep(.15)
def toast(): return g.inner_text('#toast') if g.is_visible('#toast') else ''
def settings(page):
    lib('servers')
    if not g.is_visible('#pn'): g.click('#left [data-t=gear]'); time.sleep(.2)
    g.click(f'#pn [data-g={page}]'); time.sleep(.3)
def size(w, h): g.set_viewport_size({'width': w, 'height': h}); time.sleep(.25)
def reset(): esc(); size(1180, 740); close_all(); g.reload(); g.wait_for_function('window.ui'); time.sleep(.3)

# The layout check of layout.py: nothing off the window, on top of something else, or cut without a sign.
LAYOUT = re.search(r'CHECK=r"""(.*?)"""', (ROOT / 'tests/layout.py').read_text(encoding='utf-8'), re.S).group(1)

FOCUS = "()=>{const a=document.activeElement; return !a||a===document.body||!!a.closest('#sheet')}"
DIALOGS = {
    'add server': ('servers', '#ns'), 'defaults': ('servers', '#df0'), 'run on many': ('servers', '#rm0'),
    'add login': ('logins', '#nl'), 'new key': ('logins', '#nk')}

def dialogs():
    for name, (screen, button) in DIALOGS.items():
        lib(screen); g.click(button); time.sleep(.3)
        ok(f'{name}: opens', open_sheet())
        ok(f'{name}: the keyboard starts inside it', g.evaluate("()=>!!document.activeElement?.closest('#sheet')"), g.evaluate('()=>document.activeElement?.outerHTML.slice(0,80)'))
        out = 0
        for _ in range(45):
            g.keyboard.press('Tab'); out += not g.evaluate(FOCUS)
        ok(f'{name}: Tab stays inside it', out == 0, f'{out} of 45 presses went behind the dialog: ' + g.evaluate('()=>document.activeElement.outerHTML.slice(0,100)'))
        g.keyboard.press('Escape'); time.sleep(.2)
        ok(f'{name}: Escape closes it', not open_sheet(), sheet()[:80])
        esc()
        for w, h in ((640, 400), (910, 480)):   # the smallest window, and 1366x768 at 150%
            size(w, h); lib(screen); g.click(button); time.sleep(.3)
            bad = g.evaluate("""()=>{const s=document.getElementById('sheet'), r=s.getBoundingClientRect(), out=[];
              if(r.left<0||r.top<0||r.right>innerWidth+1||r.bottom>innerHeight+1) out.push('dialog leaves the window');
              for(const b of s.querySelectorAll('button,input,select,textarea')){ if(!b.getClientRects().length||b.closest('details:not([open])')&&!b.closest('summary')) continue; b.scrollIntoView({block:'center'}); const q=b.getBoundingClientRect(), at=document.elementFromPoint(q.x+q.width/2,q.y+q.height/2);
                if(!at||!(b===at||b.contains(at)||at.contains(b)||b.closest('label')?.contains(at))) out.push((b.id||b.innerText||b.type)+' cannot be reached') } return out}""")
            ok(f'{name} at {w}x{h}: everything in it can be reached', not bad, bad[:5]); esc()
        size(1180, 740)

def forms():
    call('save', {'sheet': 'Hosts', 'rows': HOSTS}); reset()
    before = [h['name'] for h in saved('Hosts')]
    for what, fill in (('no address', {}), ('a space in the address', {'ha': 'a b'}), ('port abc', {'ha': 'h', 'hp': 'abc'}), ('port 0', {'ha': 'h', 'hp': '0'}), ('port 70000', {'ha': 'h', 'hp': '70000'}),
                       ('port -1', {'ha': 'h', 'hp': '-1'}), ('the name This PC', {'ha': 'h', 'hn': 'This PC'}), ('the group Local', {'ha': 'h', 'hg': 'local'}), ('a name in use', {'ha': 'h', 'hn': 'box'})):
        lib('servers'); g.click('#ns')
        for k, v in fill.items(): g.fill('#' + k, v)
        g.click('#sheet #ok'); time.sleep(.35)
        ok(f'a server with {what} is refused and the form stays', open_sheet() and toast() != '' and [h['name'] for h in saved('Hosts')] == before, (toast(), [h['name'] for h in saved('Hosts')][len(before):]))
        esc(); reset()
    lib('servers'); g.click('#ns'); g.fill('#ha', '10.9.9.9'); g.fill('#hn', '  twice  '); g.dblclick('#sheet #ok'); time.sleep(1)
    ok('Save pressed twice saves one server, its name trimmed', [h['name'] for h in saved('Hosts')] == before + ['twice'], [h['name'] for h in saved('Hosts')][len(before):]); esc()
    lib('servers'); g.click('#ns'); g.fill('#ha', 'me@10.9.9.8:2200'); g.press('#ha', 'Enter'); time.sleep(1)
    row = [h for h in saved('Hosts') if h['address'] == '10.9.9.8']
    ok('Return saves, and user@host:port typed as the address is taken apart', row and row[0].get('user') == 'me' and str(row[0].get('port')) == '2200' and not open_sheet(), row); esc()
    lib('servers'); g.click('#ns'); g.fill('#ha', '10.9.9.7'); g.keyboard.press('Escape'); time.sleep(.4)
    ok('Escape leaves nothing saved', not [h for h in saved('Hosts') if h['address'] == '10.9.9.7'])
    have = saved('Snippets'); lib('snip'); g.click('#sadd'); time.sleep(.3); ok('an empty snippet is not saved', len(saved('Snippets')) == len(have), saved('Snippets')[len(have):])
    g.fill('#sc', 'uptime'); g.fill('#sn', 'up'); g.dblclick('#sadd'); time.sleep(.8)
    ok('Add pressed twice saves one snippet', len(saved('Snippets')) == len(have) + 1, saved('Snippets')[len(have):])
    lib('logins'); g.click('#nl'); g.fill('#ln', 'once'); g.fill('#lu', 'me'); g.dblclick('#sheet #ok'); time.sleep(1)
    ok('a login saved with a double-click is there once', [x['name'] for x in saved('Logins')] == ['once'], saved('Logins')); esc(); reset()
    L = free(); lib('tunnel'); g.fill('#ta', str(L)); g.fill('#tb2', '127.0.0.1:1'); g.dblclick('#tadd'); time.sleep(1.5); answer(); time.sleep(1.5)
    ok('a tunnel added with a double-click is there once', len(saved('Tunnels')) == 1, saved('Tunnels')); esc(); reset()
    for t_ in saved('Tunnels'): call('tunnel', {'tunnel': t_, 'on': False})
    call('save', {'sheet': 'Tunnels', 'rows': []}); reset()
    lib('tunnel')
    for what, local, target in (('no port', '', 'a:1'), ('port abc', 'abc', 'a:1'), ('port 70000', '70000', 'a:1'), ('no target', '8001', ''), ('a target with no port', '8001', 'web')):
        g.fill('#ta', local); g.fill('#tb2', target); g.click('#tadd'); time.sleep(.4)
        ok(f'a tunnel with {what} is refused, and says so', saved('Tunnels') == [] and toast() != '', (saved('Tunnels'), toast())); esc(); reset(); lib('tunnel')

def keyboard():
    reset(); i = connect('box')
    # A server that does not report everything the Linux way (MSYS, an old kernel, a Mac) must not fill the bar with NaN.
    time.sleep(8); bar = g.inner_text('#st'); ok('the bottom bar shows no broken figures', 'NaN' not in bar and 'undefined' not in bar, bar)
    for name, keys in (('the palette', 'Control+Shift+K' if WIN else 'Meta+k'), ('find', 'Control+Shift+F' if WIN else 'Meta+f')):
        g.click('.pane .tt'); g.keyboard.press(keys); time.sleep(.3)
        inside = g.evaluate("()=>document.activeElement?.tagName==='INPUT'")
        ok(f'{name} opens ready to type', inside, g.evaluate('()=>document.activeElement?.outerHTML.slice(0,90)'))
        g.keyboard.press('Escape'); time.sleep(.3)
        ok(f'{name}: Escape goes back to the terminal', g.evaluate("()=>!!document.activeElement?.closest('.pane .tt')"), g.evaluate('()=>document.activeElement?.outerHTML.slice(0,90)'))
    g.click('.pane .tt', button='right'); time.sleep(.3)
    if g.is_visible('#menu'):
        g.keyboard.press('Escape'); time.sleep(.2); ok('the terminal menu closes with Escape', not g.is_visible('#menu'))
    close_all()

EVIL = '<img src=x onerror="window.PWN=1">'
def injection():
    call('save', {'sheet': 'Hosts', 'rows': [{'id': 'e', 'name': EVIL, 'address': '127.0.0.1', 'port': '1', 'user': '"><b id=pwn>', 'group': "<svg onload='window.PWN=2'>"}]})
    call('save', {'sheet': 'Logins', 'rows': [{'id': 'L', 'name': EVIL, 'user': EVIL, 'kind': 'password'}]})
    call('save', {'sheet': 'Snippets', 'rows': [{'id': 's', 'name': EVIL, 'command': 'echo ' + EVIL + ' {' + '"><i id=pwn>' + '}'}]})
    call('save', {'sheet': 'Tunnels', 'rows': [{'id': 't', 'name': EVIL, 'host': 'e', 'kind': 'Local', 'local': '1', 'target': EVIL}]})
    call('save', {'sheet': 'Clusters', 'rows': [{'id': 'c', 'name': EVIL, 'source': 'file', 'config': EVIL}]})
    reset(); found = []
    def look(where):
        time.sleep(.3)
        x = g.evaluate("()=>[window.PWN||0, document.querySelectorAll('img[src=x], #pwn, svg[onload]').length]")
        if x != [0, 0]: found.append((where, x))
    for k in ('servers', 'sftp', 'kube', 'logins', 'tunnel', 'snip'): lib(k); look(k)
    lib('servers'); g.click('.srv[data-h=e]', button='right'); look('server menu'); g.locator('#menu button').filter(has_text='Edit').click(); look('edit server'); esc()
    g.click('.srv[data-h=e]', button='right'); g.locator('#menu button').filter(has_text='Delete').click(); look('delete'); esc()
    g.fill('#hq', '<img'); look('search'); g.fill('#hq', '')
    g.click('#df0'); look('defaults'); esc(); g.click('#rm0'); look('run on many'); esc()
    lib('servers'); g.click('#ns'); look('add server, jump list'); g.check('#jo'); look('jump hosts'); esc()
    g.evaluate("()=>ui.connect('e')"); time.sleep(1); look('a tab and its error'); g.keyboard.press('Control+Shift+K' if WIN else 'Meta+k'); look('palette'); g.keyboard.press('Escape'); esc(); close_all()
    ok('text from the list is shown, never run or turned into page elements', not found, found)
    for s in ('Hosts', 'Logins', 'Snippets', 'Tunnels', 'Clusters'): call('save', {'sheet': s, 'rows': []})

LONG = 'payments-cluster-eu-west-01-' * 6
def fill_screens():
    call('save', {'sheet': 'Hosts', 'rows': [host('a', name=LONG, group=LONG, user='u' * 60), host('b', name='é ✓ 漢字のとても長いサーバー名' * 4), host('c', name='short', address='very.' * 30 + 'example')]})
    call('save', {'sheet': 'Logins', 'rows': [{'id': 'L', 'name': LONG, 'user': LONG, 'kind': 'password'}]})
    call('save', {'sheet': 'Snippets', 'rows': [{'id': 's', 'name': LONG, 'command': LONG * 4}]})
    call('save', {'sheet': 'Tunnels', 'rows': [{'id': 't', 'name': LONG, 'host': 'a', 'kind': 'Local', 'local': '8001', 'target': LONG + ':80'}]})
    call('save', {'sheet': 'Clusters', 'rows': [{'id': 'c', 'name': LONG, 'source': 'server', 'host': 'a'}]})
    reset()

def layout():
    fill_screens(); found = {}
    def look(where):
        time.sleep(.3)
        for x in g.evaluate(LAYOUT): found.setdefault(x[:160], []).append(where)
    for w, h in ((640, 400), (910, 480), (1180, 740)):
        size(w, h)
        for k in ('servers', 'logins', 'tunnel', 'snip', 'kube', 'sftp'): lib(k); look(f'{k} {w}'); g.screenshot(path=str(shots / f'ux-long-{k}-{w}.png'))
        for page in ('look', 'color', 'data', 'logs', 'keys'): settings(page); look(f'settings {page} {w}')
    size(1180, 740)
    ok('very long and wide names fit every screen at three window sizes', not found, {k: v[:3] for k, v in list(found.items())[:8]})

# Text against what is behind it. 3 to 1 is the least that stays readable for interface text.
CONTRAST = r"""()=>{const rgb=s=>{const m=s.match(/[\d.]+/g); if(!m) return null; const k=s.startsWith('color(')?255:1; return [m[0]*k,m[1]*k,m[2]*k,m[3]===undefined?1:+m[3]]};
  const mix=(top,under)=>[0,1,2].map(i=>top[i]*top[3]+under[i]*(1-top[3])).concat(1);
  const behind=e=>{const stack=[]; for(let n=e;n;n=n.parentElement){const c=rgb(getComputedStyle(n).backgroundColor); if(c&&c[3]) {stack.push(c); if(c[3]===1) break}} let base=rgb(getComputedStyle(document.body).backgroundColor); if(!base||!base[3]) base=document.documentElement.dataset.look==='light'?[255,255,255,1]:[20,22,28,1]; for(const c of stack.reverse()) base=mix(c,base); return base};
  const lum=c=>[0,1,2].map(i=>{const v=c[i]/255; return v<=.03928?v/12.92:((v+.055)/1.055)**2.4}).reduce((t,v,i)=>t+v*[.2126,.7152,.0722][i],0);
  const out=[]; for(const e of document.querySelectorAll('button,label,b,span,small,code,h2,h4,p,summary,i')){ if(!e.getClientRects().length||e.closest('.xterm,.sch,.cols,#dr:not(.open),[hidden],:disabled')) continue;
    const t=[...e.childNodes].filter(n=>n.nodeType===3).map(n=>n.textContent).join('').trim(); if(!/[A-Za-z0-9]/.test(t)) continue; let o=1; for(let n=e;n;n=n.parentElement) o*=+getComputedStyle(n).opacity; if(o<.1) continue;
    const bg=behind(e), c=rgb(getComputedStyle(e).color), fg=mix([c[0],c[1],c[2],c[3]*o],bg), a=lum(fg), b=lum(bg), r=(Math.max(a,b)+.05)/(Math.min(a,b)+.05); if(r<3) out.push(`${r.toFixed(1)} "${t.slice(0,30)}" ${e.tagName.toLowerCase()}.${String(e.className).split(' ')[0]}`) } return [...new Set(out)]}"""

def contrast():
    for theme in ('dark', 'light'):
        settings('look'); g.click(f'#pg .seg[data-g=look] [data-v={theme}]'); time.sleep(.6); found = {}
        def look(where):
            time.sleep(.4)
            for x in g.evaluate(CONTRAST): found.setdefault(x, where)
        for k in ('servers', 'logins', 'tunnel', 'snip', 'kube', 'sftp'): lib(k); look(k)
        for page in ('look', 'color', 'data', 'logs', 'keys'): settings(page); look('settings ' + page)
        lib('servers'); g.click('#ns'); look('add server'); esc(); g.click('#df0'); look('defaults'); esc(); g.click('.srv >> nth=0', button='right'); look('menu'); g.keyboard.press('Escape')
        g.screenshot(path=str(shots / f'ux-{theme}.png'))
        ok(f'{theme} theme: all interface text can be read against its background', not found, [f'{k} ({v})' for k, v in list(found.items())[:10]])

def names():
    found = {}
    def look(where):
        time.sleep(.2)
        for x in g.evaluate("""()=>[...document.querySelectorAll('button,input,select,textarea,[role=button]')].filter(e=>e.getClientRects().length&&!e.closest('.xterm,[hidden],#dr:not(.open)')&&e.type!=='hidden')
            .filter(e=>!(e.innerText?.trim()||e.getAttribute('aria-label')||e.title||e.placeholder||e.labels?.[0]?.innerText.trim())).map(e=>e.outerHTML.slice(0,90))"""): found.setdefault(x, where)
    for k in ('servers', 'logins', 'tunnel', 'snip', 'kube', 'sftp'): lib(k); look(k)
    for page in ('look', 'color', 'data', 'logs', 'keys'): settings(page); look('settings ' + page)
    for name, (screen, button) in DIALOGS.items(): lib(screen); g.click(button); look(name); esc()
    ok('every control has a name a screen reader can say', not found, list(found.items())[:8])

def rough():
    reset(); call('save', {'sheet': 'Hosts', 'rows': HOSTS}); reset()
    nodes = lambda: g.evaluate("()=>document.getElementsByTagName('*').length")
    screens = ('servers', 'logins', 'tunnel', 'snip', 'kube', 'sftp')
    for k in screens: lib(k)
    lib('servers'); start = nodes(); t = time.time()
    for n in range(300): g.evaluate('k=>ui.lib(k)', screens[n % 6])
    lib('servers'); time.sleep(1)
    ok('300 screen changes in a row leave nothing piled up', nodes() <= start + 30 and not errs, (start, nodes(), errs[:3]))
    for n in range(40): g.evaluate("()=>ui.connect('tn')")
    ok('40 tabs open', until(lambda: g.evaluate('()=>ui.panes.size') == 40, 30), g.evaluate('()=>ui.panes.size'))
    t = time.time()
    for n in range(60): g.keyboard.press('Control+Tab' if WIN else 'Meta+Shift+]')
    took = time.time() - t; ok('and changing between them stays quick', took < 30 and g.evaluate('()=>1') == 1, f'{took:.1f}s for 60')
    size(640, 400); ok('the tab bar still fits the smallest window', g.evaluate("()=>document.getElementById('tools').getBoundingClientRect().right<=innerWidth+1&&document.documentElement.scrollWidth<=innerWidth")); size(1180, 740)
    for n in range(3): close_all()
    ok('all 40 close', g.evaluate('()=>ui.panes.size') == 0, g.evaluate('()=>ui.panes.size'))
    # Random clicks and typing on the list screens. No terminals, no file lists, nothing that runs a command.
    r = random.Random(int(os.environ.get('SEED', '7'))); done = 0
    call('save', {'sheet': 'Snippets', 'rows': [{'id': 's', 'name': 'x', 'command': 'echo {a}'}]}); reset()
    PICK = """()=>{const root=document.getElementById('shade').style.display==='grid'?document.getElementById('sheet'):!document.getElementById('menu').hidden?document.getElementById('menu'):document.getElementById('app');
      return [...root.querySelectorAll('button,input,select,textarea,label,summary,[data-h]')].filter(e=>e.getClientRects().length&&!e.closest('.pane,#files,#fp,#dr,.xterm')&&!/^(Run|Connect|Open|Paste|Choose|Import|Check|Update|Show|Reveal)/i.test(e.innerText.trim())&&!e.matches('[data-h],[data-r],[data-pp],#rm0,#go,input[type=file],[data-b]'))
        .map((e,i)=>{e.setAttribute('data-mk',i);return i})}"""
    for step in range(700):
        if step % 25 == 0: esc(); lib(r.choice(('servers', 'logins', 'tunnel', 'snip', 'kube'))) if r.random() < .8 else settings(r.choice(('look', 'color', 'keys')))
        items = g.evaluate(PICK)
        try:
            what = r.random()
            if what < .08: g.keyboard.press('Escape')
            elif what < .2: g.keyboard.type(r.choice(('a', '1', ' ', '<', '"', 'é', '999999', ':', '@', '../')));
            elif what < .24: g.keyboard.press(r.choice(('Tab', 'Shift+Tab', 'Backspace', 'ArrowDown')))
            elif items: g.locator(f'[data-mk="{r.choice(items)}"]').first.click(timeout=700, button='right' if r.random() < .05 else 'left'); done += 1
        except Exception: pass   # covered or gone by now, as for a person
        if errs: break
        if g.evaluate('()=>ui.panes.size'): close_all()
    esc()
    ok(f'700 random actions ({done} clicks) raise no error', not errs, errs[:3])
    reset(); ok('and the saved data still loads', isinstance(saved('Hosts'), list) and not call('init').get('trouble'))

def wording():
    """Every screen as a Windows user reads it: no unfilled blanks, no Mac words, no control poking out of its card."""
    c = br.new_context(viewport=dict(width=1180, height=740), user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/130 Edg/130')
    p = c.new_page(); p.goto(f'http://127.0.0.1:{WEB}/?port={E["PORT"]}'); p.wait_for_function('window.ui'); found = []
    def look(where):
        time.sleep(.35)
        found.extend((where, x) for x in p.evaluate("""()=>{const t=document.body.innerText+[...document.querySelectorAll('input,textarea')].filter(e=>e.getClientRects().length).map(e=>e.placeholder).join(' ');
          const bad=[...t.matchAll(/\\$\\{\\w*|\\bundefined\\b|\\bNaN\\b|\\[object|⌘|\\bCmd\\b|\\bthis Mac\\b|\\bMatch Mac\\b|\\bFinder\\b/g)].map(m=>t.slice(Math.max(0,m.index-40),m.index+30));
          for(const s of document.querySelectorAll('.card .seg button')){ if(!s.getClientRects().length) continue; const r=s.getBoundingClientRect(), k=s.closest('.card').getBoundingClientRect(); if(r.right>k.right+1||s.scrollWidth>s.clientWidth+1) bad.push('cut off: '+s.innerText) }
          return bad}"""))
    for k in ('servers', 'sftp', 'logins', 'tunnel', 'snip', 'kube'): p.evaluate('k=>ui.lib(k)', k); look(k)
    p.evaluate("()=>ui.lib('servers')"); p.click('#ns'); look('add server'); p.keyboard.press('Escape'); p.click('#df0'); look('defaults'); p.keyboard.press('Escape')
    p.click('#left [data-t=gear]')
    for page in ('look', 'color', 'data', 'logs', 'keys'): p.click(f'#pn [data-g={page}]'); look('settings ' + page)
    p.screenshot(path=str(shots / 'ux-windows.png')); c.close()
    ok('nothing a Windows user reads is unfilled, about the Mac, or cut off', not found, found[:8])

part('the words and controls on Windows', wording)
part('dialogs and the keyboard', dialogs)
part('forms', forms)
part('keys in the terminal', keyboard)
part('text is never markup', injection)
part('long names', layout)
part('contrast', contrast)
part('names of controls', names)
part('rough use', rough)
finish('ux.png')
