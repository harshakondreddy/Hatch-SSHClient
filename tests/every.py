# Presses every button, switch and row on every screen, one at a time. Reports controls with no name,
# controls that do nothing and script errors. Needs what ui.py needs.
import pathlib
SRC=(pathlib.Path(__file__).parent/'ui.py').read_text(); HEAD=SRC[:SRC.index("    ok('empty list offers")]; TAIL=SRC[SRC.index("finally:"):]
BODY=r'''
    LIST=r"""()=>{const top=['#menu','#shade','#page'].map(s=>document.querySelector(s)).find(e=>e&&!e.hidden&&getComputedStyle(e).display!=='none');
      const seen=e=>{const r=e.getBoundingClientRect();if(!r.width||!r.height)return false;for(let n=e;n&&n!==document.body;n=n.parentElement){const s=getComputedStyle(n);if(s.visibility==='hidden'||s.display==='none')return false}return true};
      const count={};return [...(top||document.body).querySelectorAll('button,[role=button],input,select,textarea,summary,[data-h],[data-f],[data-z],[data-c]:not(#tb),[data-x]')].filter(seen).map(e=>{
        const name=(e.getAttribute('aria-label')||e.title||e.innerText||e.placeholder||e.closest('label,.line')?.innerText||'').trim().replace(/\s+/g,' ').slice(0,40);
        const key=[e.tagName,e.id,JSON.stringify(e.dataset),name].join('|'); count[key]=(count[key]||0)+1; return {key,n:count[key]-1,name,tag:e.tagName,type:e.type||'',off:!!e.disabled,html:e.outerHTML.slice(0,90)}})}"""
    # what a person could notice: the page, what is typed, which field has the cursor, the settings and the terminals
    STATE=r"""()=>document.body.innerHTML.replace(/style="[^"]*"|<div class="xterm[\s\S]*?<\/section>/g,'')+[...document.querySelectorAll('input,select,textarea')].map(e=>e.value+e.checked).join()+(document.activeElement?.outerHTML||'').slice(0,80)+document.documentElement.outerHTML.slice(0,300)+localStorage.length+JSON.stringify(localStorage)+[...window.ui.panes.values()].map(p=>p.id+':'+p.live+p.term.cols).join()"""
    TAG=r"""([key,n])=>{const seen={};for(const e of document.querySelectorAll('button,[role=button],input,select,textarea,summary,[data-h],[data-f],[data-z],[data-c]:not(#tb),[data-x]')){const r=e.getBoundingClientRect();if(!r.width||!r.height||getComputedStyle(e).visibility==='hidden')continue;
        const name=(e.getAttribute('aria-label')||e.title||e.innerText||e.placeholder||e.closest('label,.line')?.innerText||'').trim().replace(/\s+/g,' ').slice(0,40);
        const k=[e.tagName,e.id,JSON.stringify(e.dataset),name].join('|'); if(k!==key)continue; seen[k]=(seen[k]||0); if(seen[k]++===n){document.querySelectorAll('[data-now]').forEach(x=>x.removeAttribute('data-now'));e.setAttribute('data-now','1');return true}}return false}"""
    nameless,dead,broke,missed={},{},{},{}; total=0; ONLY=os.environ.get('ONLY','')
    def calm():
        for _ in range(3): g.keyboard.press('Escape')
        g.evaluate("()=>{const m=document.getElementById('menu'); if(m)m.hidden=true}"); g.mouse.move(600,700)
        if g.is_visible('#shade'): g.evaluate("()=>document.querySelector('#sheet [data-shut]')?.click()")
    def sweep(screen,setup,limit=80):
        global total
        if ONLY and screen not in ONLY.split(','): return
        def unfold():   # pressing a group header folds it, and that is saved
            srv()
            while g.locator('#sl h4 button[aria-expanded=false]').count(): g.locator('#sl h4 button[aria-expanded=false]').first.click()
        try: calm(); unfold(); calm(); setup(); time.sleep(.4)
        except Exception as x: missed.setdefault(screen,[]).append('could not open: '+str(x)[:200]); print('   could not open',screen,chr(10).join(str(x).splitlines()[1:14]),flush=True); return
        items=g.evaluate(LIST); done=set()
        for it in items[:limit]:
            k=(it['key'],it['n'])
            if not it['name']: nameless.setdefault(it['html'],screen)
            if it['off']: continue
            short=(it['tag'],re.sub(r'web-\d+|\d+','#',it['name']))
            if list(done).count(short)>0: continue
            done.add(short)
            try:
                calm(); unfold() if screen=='servers' else None; calm(); setup(); time.sleep(.25)
                if not g.evaluate(TAG,list(k)): missed.setdefault(screen,[]).append(it['name']); continue
                e=g.locator('[data-now]'); before=g.evaluate(STATE); n=len(errs); total+=1
                if it['tag']=='SELECT': vals=e.evaluate('e=>[...e.options].map(o=>o.value)'); len(vals)>1 and e.select_option(vals[1] if e.input_value()==vals[0] else vals[0],timeout=2000)
                elif it['tag'] in ('INPUT','TEXTAREA') and it['type'] not in ('checkbox','radio','range','button','file'): e.click(timeout=2000); g.keyboard.type('1')
                else: e.click(timeout=2000)
                time.sleep(.35)
                if len(errs)>n: broke.setdefault(f'{screen}: {it["name"]}',errs[n][:200])
                elif g.evaluate(STATE)==before and it['tag'] not in ('INPUT','TEXTAREA'): dead.setdefault(screen,[]).append(it['name'] or it['html'])
            except Exception as x: missed.setdefault(screen,[]).append(f'{it["name"]}: {str(x).splitlines()[0][:80]}')
        print(f'   {screen}: {len(items)} controls, {len(done)} kinds pressed',flush=True)
        for t,d in (('DID NOTHING',dead),('COULD NOT PRESS',missed)):
            screen in d and print(f'     {t}: {d[screen]}',flush=True)
    def add(name,group):
        srv(); g.click('#ns'); g.fill('#hn',name); g.fill('#ha','scfree@127.0.0.1:2391'); g.fill('#hg',group); g.click('#sheet #ok'); until(lambda:name in g.inner_text('#sl'))
    live=lambda n=1: until(lambda:g.evaluate('()=>[...ui.panes.values()].filter(p=>p.live).length')>=n,15000)
    def trust():
        until(lambda:g.is_visible('#sheet #ok') or live(1),8000)
        if g.is_visible('#sheet') and 'First time' in g.inner_text('#sheet'): g.click('#sheet #ok')
    for i in range(3): add(f'web-{i+1:02d}',['Kubernetes','Production','Lab'][i])
    login('ops login','scfree',PW)
    def terminal():
        if g.is_visible('#page'): g.click('#pd')
        if not g.evaluate("()=>ui.panes.size===1&&ui.active?.name==='web-01'&&ui.active.live"):
            for _ in range(20):
                if not g.evaluate('()=>ui.panes.size'): break
                g.evaluate("()=>document.querySelector('.tab [data-x],.nm [data-c]')?.click()"); time.sleep(.2); g.is_visible('#sheet .warn') and g.click('#sheet .warn')
            host('web-01'); trust(); live()
        if g.is_visible('#lib'): g.locator('.tab,.nm').first.click()
        live()
    def withfiles(): terminal(); files(True); g.click('#who button:has-text("scfree")'); g.click('#bho'); until(lambda:'note.txt' in side())
    def nofiles(): terminal(); files(False)
    def split():
        nofiles()
        if g.locator('.pane:visible').count()<2: g.click('#tools [data-t=right]'); live(2); time.sleep(.5)
    def page(k):
        def go():
            if not g.is_visible('#page'): srv(); g.click('#left [data-t=gear]')
            g.click(f'#pn [data-g={k}]')
        return go
    for k in ('servers','logins','tunnel','snip','sftp'): sweep(k,lambda k=k:srv(k))
    def form(): srv(); g.click('#ns')
    def editform(): srv(); srow('web-01').click(button='right'); g.locator('#menu button').filter(has_text='Edit').click()
    def defaults(): srv(); g.click('#df0')
    def many(): srv(); g.click('#rm0')
    def loginform(): srv('logins'); g.click('#nl')
    def card(): srv(); srow('web-02').click(button='right')
    for n,f in [('add server',form),('edit server',editform),('defaults',defaults),('run on many',many),('add login',loginform),('server menu',card)]: sweep(n,f)
    for k in ('look','color','data','keys'): sweep('settings '+k,page(k))
    sweep('terminal',nofiles); sweep('file side bar',withfiles)
    def filemenu(): withfiles(); g.locator('#fp .file').filter(has_text='note.txt').click(button='right')
    def dirmenu(): withfiles(); g.locator('#fp .file').filter(has_text='work').click(button='right')
    def editor(): withfiles(); g.locator('#fp .file').filter(has_text='note.txt').dblclick(); until(lambda:g.is_visible('#sheet textarea'))
    def findbox(): nofiles(); g.evaluate('()=>ui.active.find()')
    def palette(): nofiles(); g.keyboard.press('Meta+k'); g.keyboard.press('Control+k') if not g.is_visible('#shade') else None
    def termmenu(): nofiles(); g.locator('.pane.on .tt').click(button='right')
    def tabmenu(): nofiles(); g.locator('.tab').first.click(button='right')
    for n,f in [('file menu',filemenu),('folder menu',dirmenu),('editor',editor),('find',findbox),('palette',palette),('terminal menu',termmenu),('tab menu',tabmenu),('split',split)]: sweep(n,f)
    print('\nCONTROLS PRESSED',total)
    for t,d in (('NO NAME',nameless),('DID NOTHING',dead),('SCRIPT ERROR',broke),('COULD NOT PRESS',missed)):
        for k,v in d.items(): print(f'   {t}  {k}  {v}',flush=True)
    ok('every control has a name',not nameless,str(len(nameless))); ok('no control throws a script error',not broke,str(len(broke)))
'''
exec(compile(HEAD+BODY+TAIL,'every','exec'))
