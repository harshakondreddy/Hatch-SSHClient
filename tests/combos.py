# Features together, not one at a time: every kind of key with and without a jump host and startup commands; splits
# with type-in-all and highlight words; every theme, font and text size at three window sizes.
# Run on a throwaway machine after the test build: python tests/combos.py
from sshd_harness import *
import itertools, re

def lib(k): g.evaluate('k=>ui.lib(k)', k); time.sleep(.25)
def reset():
    for _ in range(3):
        if g.is_visible('#sheet') or g.is_visible('#menu'): g.keyboard.press('Escape'); time.sleep(.15)
    g.set_viewport_size({'width': 1180, 'height': 740}); close_all(); g.reload(); g.wait_for_function('window.ui'); time.sleep(.3)
LAYOUT = re.search(r'CHECK=r"""(.*?)"""', (ROOT / 'tests/layout.py').read_text(encoding='utf-8'), re.S).group(1)

def logins():
    """Every key with and without a jump host, with and without a startup command."""
    keys = {'plain': '~/.ssh/plain', 'rsa': '~/.ssh/rsa', 'locked': '~/.ssh/locked'}
    combos = list(itertools.product(keys, ('', 'box'), ('', 'echo start-$((2+3))')))
    rows = [host(f'c{n}', B if jump else A, key=keys[k], jump=jump, after=after) for n, (k, jump, after) in enumerate(combos)]
    use(rows)
    for n, (k, jump, after) in enumerate(combos):
        what = f'{k} key, {"through a jump host" if jump else "direct"}, {"with" if after else "no"} startup command'
        i = connect(f'c{n}', False)
        def ready():
            answer()
            if g.is_visible('#sheet #pw'): g.fill('#sheet #pw', 'open sesame'); g.click('#sheet #ok'); time.sleep(.5)
            return g.evaluate('i=>ui.panes.get(i)?.ready===true', i)
        good = until(ready, 40)
        if good:
            send(i, f'echo in-$((10+{n}))')
            good = see(i, f'in-{10 + n}') and (not after or see(i, 'start-5'))
        ok(what + ': logs in', good, (text(i).strip()[-300:], sheet()[:100]))
        if good:
            f = files(f'c{n}'); got = api('ls', {'id': f, 'path': posix(srv), 'root': False}); api('close', {'id': f})
            ok(what + ': and its files open', 'ok' in got, got)
        close_all()
    use()

def splits():
    """1 to 4 panes, type in all, and a highlight word in any capitals."""
    reset(); lib('servers'); g.click('#left [data-t=gear]'); g.click('#pn [data-g=color]')
    g.fill('#wt', 'wedged'); g.set_checked('#wm', False); g.set_checked('#ww', False); g.click('#wadd') if g.is_visible('#wadd') else g.press('#wt', 'Enter'); time.sleep(.6); g.click('#pd')
    first = connect('box'); ids = [first]
    for n, side in ((2, 'right'), (3, 'down'), (4, 'right')):
        g.click(f'#tools [data-t={side}]'); until(lambda: g.evaluate('()=>ui.panes.size') == n)
        until(lambda: (answer(), g.evaluate('()=>[...ui.panes.values()].every(p=>p.ready)'))[1], 40)
        ids = g.evaluate('()=>[...ui.panes.keys()]')
        g.click('#tools [data-t=all]'); time.sleep(.3); g.click('.pane.on .tt'); g.keyboard.type(f'clear; echo "Wedged WEDGED wedged n{n}-$((1+1))"'); g.keyboard.press('Enter')
        ok(f'{n} panes, type in all: every pane runs it', until(lambda: all(f'n{n}-2' in text(i) for i in ids), 20), [text(i).strip()[-80:] for i in ids])
        lit = lambda: g.evaluate("()=>[...document.querySelectorAll('.pane')].filter(p=>p.offsetParent).map(p=>p.querySelectorAll('.xterm-decoration').length)")
        ok(f'{n} panes: the word is colored in each, in any capitals', until(lambda: len(lit()) == n and min(lit()) >= 3, 10), lit())
        g.screenshot(path=str(shots / f'combo-split-{n}.png'))
        g.click('#tools [data-t=all]'); time.sleep(.3); g.click('.pane.on .tt'); g.keyboard.type(f'echo one-$(({n}+100))'); g.keyboard.press('Enter'); time.sleep(1.5)
        ok(f'{n} panes, type in all off again: only one runs it', sum(f'one-{n + 100}' in text(i) for i in ids) == 1, [f'one-{n + 100}' in text(i) for i in ids])
    close_all()

def paths():
    """A long path in a narrow SFTP pane: the arrows keep their size and do not sit on the names."""
    reset(); g.set_viewport_size({'width': 660, 'height': 440}); lib('sftp'); time.sleep(.6)
    arrows = g.evaluate("()=>[...document.querySelectorAll('.cr i')].filter(i=>i.offsetParent).map(i=>i.getBoundingClientRect().width)")
    ok('in a narrow window the arrows in a path keep their size', arrows and min(arrows) >= 8, arrows); g.screenshot(path=str(shots / 'combo-path.png'))

def looks():
    """Theme x font x text size x window size, with two panes and the files open."""
    reset(); connect('box'); g.click('#tools [data-t=right]'); until(lambda: (answer(), g.evaluate('()=>ui.panes.size===2 && [...ui.panes.values()].every(p=>p.ready)'))[1], 40)
    g.click('#tools [data-t=dir]'); time.sleep(.8)
    for look, font, size_ in itertools.product(('dark', 'light'), ('SF Mono', 'JetBrains Mono', 'IBM Plex Mono', 'Source Code Pro'), ('smallest', 'usual', 'largest')):
        g.click('#left [data-t=gear]'); g.click('#pn [data-g=look]'); g.click(f'#pg .seg[data-g=look] [data-v={look}]'); g.click(f'#pg [data-v="{font}"]')
        if size_ != 'usual':
            g.evaluate("v=>{const r=document.querySelector('#fr'); r.value=v?r.max:r.min; r.dispatchEvent(new Event('input',{bubbles:true})); r.dispatchEvent(new Event('change',{bubbles:true}))}", size_ == 'largest')
        else: g.fill('#fr', '13')
        g.click('#pd'); time.sleep(.2)
        for w, h in ((660, 440), (1100, 720), (1920, 1080)):
            g.set_viewport_size({'width': w, 'height': h}); time.sleep(.35)
            bad = g.evaluate(LAYOUT)
            small = g.evaluate("()=>[...ui.panes.values()].filter(p=>p.el.offsetParent).map(p=>[p.term.cols,p.term.rows]).filter(([c,r])=>c<8||r<3)")
            cut = g.evaluate("()=>[...document.querySelectorAll('#who button')].filter(b=>b.offsetParent&&b.textContent.length<8&&b.scrollWidth>b.clientWidth).map(b=>b.textContent)")
            out_ = g.evaluate("()=>{const h=document.querySelector('#fp header'); if(!h||!h.offsetParent) return []; const k=[...h.children].filter(c=>c.offsetParent).map(c=>c.getBoundingClientRect()), R=h.getBoundingClientRect().right; return k.some((r,i)=>r.right>R+1||i&&r.left<k[i-1].right-1)?['the files header overlaps']:[]}")
            bad = bad or cut or out_
            ok(f'{look}, {font}, {size_} text at {w}x{h}: nothing overlaps or is cut, and the terminals keep room', not bad and not small, (bad[:4] if isinstance(bad, list) else bad, small))
            if font == 'SF Mono' or w == 660: g.screenshot(path=str(shots / f'combo-{look}-{font.split()[0]}-{size_}-{w}.png'))
        g.set_viewport_size({'width': 1180, 'height': 740}); time.sleep(.2)
    close_all()

for name, f in (('logins', logins), ('splits', splits), ('looks', looks), ('paths', paths)): part(name, f)
finish('combos-end.png')
