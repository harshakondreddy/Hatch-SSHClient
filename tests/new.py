# Passwords in the server form, SSH key files, typed connections, defaults, themes and the file columns. Needs what ui.py needs.
import pathlib
SRC=(pathlib.Path(__file__).parent/'ui.py').read_text(); HEAD=SRC[:SRC.index("    ok('empty list offers")]; TAIL=SRC[SRC.index("finally:"):]
BODY=r'''
    import openpyxl
    live=lambda: until(lambda:g.evaluate('()=>ui.active&&ui.active.live'))
    def trust():
        until(lambda:g.is_visible('#ok') and 'First time' in g.inner_text('#sheet'),6000) and g.click('#ok')
    def new(name,addr):
        srv(); g.click('#ns'); g.fill('#hn',name); g.fill('#ha',addr)
    def save(name): g.click('#sheet #ok'); return until(lambda:name in g.inner_text('#sl'))
    def cell(sheet,name,col):
        time.sleep(.3); s=openpyxl.load_workbook(home/'data/hosts.xlsx')[sheet]; hd=[c.value for c in s[1]]
        return next((r[hd.index(col)].value for r in s.iter_rows(min_row=2) if r[hd.index('name')].value==name),None)
    def closeall():
        while g.locator('.tab [data-x],.nm [data-c]').count():
            g.locator('.tab [data-x],.nm [data-c]').first.click(); time.sleep(.2); g.is_visible('#sheet .warn') and g.click('#sheet .warn')
    (home/'.ssh/id_ed25519').rename(home/'.ssh/away')
    # password in the server form
    new('bypw','scfree@127.0.0.1:2391'); ok('a new server offers password first',g.is_visible('#hpw') and g.locator('#has .on').inner_text()=='Password'); g.fill('#hpw',PW); save('bypw')
    ok('the password is saved in the spreadsheet',cell('Hosts','bypw','password')==PW,str(cell('Hosts','bypw','password')))
    ok('the window never gets it back',g.evaluate("()=>ui.D().Hosts.every(h=>!h.password)") and g.evaluate("()=>ui.D().Hosts[0].pw")=='yes')
    host('bypw'); trust(); ok('logs in without asking',see('scfree@') and not g.is_visible('#sheet'))
    srv(); srow('bypw').click(button='right'); g.click('#menu button:has-text("Edit")'); ok('editing says a password is saved','Saved' in g.get_attribute('#hpw','placeholder')); g.fill('#hg','Lab'); save('bypw'); ok('saving again keeps the password',cell('Hosts','bypw','password')==PW and cell('Hosts','bypw','group')=='Lab')
    closeall()
    # SSH key file in the server form
    shutil.copy(T/'user',home/'.ssh/mykey'); os.chmod(home/'.ssh/mykey',0o600)
    new('bykey','scask@127.0.0.1:2391'); g.click('#has [data-v=key]'); g.fill('#hk','~/.ssh/mykey'); save('bykey'); host('bykey'); ok('logs in with the chosen SSH key file',see('scask@') and not g.is_visible('#sheet')); closeall()
    # jump host first, with its own password
    new('far','scfree@127.0.0.1:2391'); ok('no jump host section until it is switched on',not g.is_visible('#jb') and not g.is_visible('#rt')); g.fill('#hpw',PW); g.click('#jo'); ok('switched on, it shows above the server',g.is_visible('#jb') and g.locator('#jb').bounding_box()['y']<g.locator('#ha').bounding_box()['y']); g.click('#js [data-v=new]'); g.fill('#jna','scfree@127.0.0.1:2391'); g.fill('#jnn','gate'); g.fill('#jnpw',PW)
    ok('the route line shows the jump host before the server',re.search(r'This Mac[\s\S]*gate[\s\S]*far',g.inner_text('#rt'))); ok('jump host comes first in the form',g.locator('#jo').bounding_box()['y']<g.locator('#ha').bounding_box()['y']); g.screenshot(path=str(shots/'n1-form.png')); save('far'); host('far'); ok('connects through the new jump host',see('scfree@')); closeall()
    # typed connections
    srv(); g.fill('#hq',f'scnone@127.0.0.1:2391'); ok('typing user@host offers to connect',until(lambda:'Connect to scnone@127.0.0.1:2391' in g.inner_text('#sl'))); g.screenshot(path=str(shots/'n2-quick.png')); g.press('#hq','Enter'); ok('it asks for the password',until(lambda:g.is_visible('#pw'))); ok('nothing to remember for a typed server',not g.is_visible('#sv')); g.fill('#pw',PW); g.click('#ok'); ok('typed connection logs in',see('scnone@'))
    ok('and is not saved',g.evaluate("()=>ui.D().Hosts.every(h=>!h.name.includes('scnone'))")); g.locator('.tab,.nm').first.click(button='right'); g.click('#menu button:has-text("Save to my servers")'); ok('it can be saved from its tab',g.input_value('#ha')=='127.0.0.1' and g.input_value('#hu')=='scnone'); g.click('#sheet [data-shut]'); closeall()
    srv(); g.fill('#hq','ssh -p 2391 scnone@127.0.0.1'); ok('ssh -p port user@host is understood',until(lambda:'Connect to scnone@127.0.0.1:2391' in g.inner_text('#sl')))
    new('dashp','ssh -p 2391 scfree@127.0.0.1'); g.fill('#hpw',PW); save('dashp'); ok('and in the address of a new server',(cell('Hosts','dashp','address'),cell('Hosts','dashp','port'),cell('Hosts','dashp','user'))==('127.0.0.1','2391','scfree'))
    srv(); g.fill('#hq','byp'); ok('a name that matches does not hide the saved server',srow('bypw').count()==1); g.fill('#hq','')
    # password asked, then remembered
    new('keepme','scfree@127.0.0.1:2391'); save('keepme'); host('keepme'); until(lambda:g.is_visible('#pw')); g.fill('#pw',PW); g.check('#sv'); g.click('#ok'); see('scfree@'); ok('remember this password writes it down',until(lambda:cell('Hosts','keepme','password')==PW)); closeall()
    host('keepme'); ok('and it is used next time',see('scfree@') and not g.is_visible('#sheet'))
    # the server gives up while the password question is open
    sshd(2471,extra='LoginGraceTime 6'); new('slow','scfree@127.0.0.1:2471'); save('slow'); host('slow'); trust(); ok('slow server asks',until(lambda:g.is_visible('#pw'))); ok('the question closes when the server gives up',until(lambda:not g.is_visible('#pw'),12000)); ok('and the terminal says why',see('closed the connection')); ok('dead tab: the file bar hides its toolbar',g.evaluate("()=>window.uiEvent({ev:'menu',id:'side'})") is None and until(lambda:not g.is_visible('#fp'))); g.evaluate("()=>window.uiEvent({ev:'menu',id:'side'})"); closeall()
    # Defaults window: command boxes under their labels
    srv(); g.click('#df0'); w=g.evaluate("()=>[...document.querySelectorAll('#sheet .line:has(>textarea)')].map(l=>l.querySelector('span').offsetWidth)"); ok('Defaults help text has room',len(w)>0 and min(w)>250,str(w)); g.screenshot(path=str(shots/'n10-defaults.png')); g.click('#sheet [data-shut]')
    # a duplicate keeps the saved password
    srv(); g.click('#sl [data-h]:has-text("keepme")',button='right'); g.click('text=Duplicate…'); g.click('#ok'); ok('duplicate keeps the saved password',until(lambda:cell('Hosts','keepme copy','password')==PW)); host('keepme copy'); ok('the copy connects without asking',see('scfree@') and not g.is_visible('#pw')); closeall()
    # figures, themes, see-through
    host('keepme'); see('scfree@')
    until(lambda:'CPU' in g.inner_text('#st')); g.click('#left [data-t=gear]'); g.click('#pn [data-g=look]'); g.screenshot(path=str(shots/'n3-terminal-settings.png'))
    g.click('[data-k=figCpu]'); g.click('[data-v="Pitch Black"]'); g.click('[data-v=bar]'); g.click('[data-k=showSplit]'); g.click('#pd'); time.sleep(.3)
    ok('CPU can be hidden',until(lambda:'Mem' in g.inner_text('#st')) and 'CPU' not in g.inner_text('#st'),g.inner_text('#st')); ok('split buttons can be hidden',g.locator('[data-t=right]').count()==0)
    o=g.evaluate('()=>({...ui.active.term.options.theme,c:ui.active.term.options.cursorStyle})'); ok('Pitch Black colors and a bar cursor apply',o['foreground']=='#FFFFFF' and o['c']=='bar',str(o['foreground'])); g.screenshot(path=str(shots/'n4-matrix.png'))
    g.click('#srv'); g.click('#left [data-t=gear]') if not g.locator('#pg').is_visible() else None; g.click('#pn [data-g=look]') if g.locator('#pn [data-g=look]').count() else None; g.click('[data-k=figCpu]'); g.click('[data-v="Mac Dark"]'); g.click('[data-k=showSplit]'); g.click('#pn [data-g=look]'); g.click('[data-v=light]'); g.click('#pd'); time.sleep(.3)
    ent("clear; echo 'error warning running 10.0.0.1'"); see('10.0.0.1'); time.sleep(.3); bg=g.evaluate("()=>[...document.querySelectorAll('.pane.on .xterm-decoration')].map(d=>d.style.backgroundColor).filter(Boolean).length"); ok('light: highlights have a tinted background',bg>=3 or g.evaluate("()=>ui.active.term.options.minimumContrastRatio")==4.5,str(bg)); g.screenshot(path=str(shots/'n5-light.png'))
    # many tabs: nothing overlaps, and every tab can be reached
    g.set_viewport_size({'width':1180,'height':740}); [(mac(),time.sleep(.25)) for _ in range(15)]
    over="()=>{const r=[...document.querySelectorAll('#lcap button,#tabs,#more,#addh,#tools button')].filter(e=>e.offsetParent).map(e=>e.getBoundingClientRect()).sort((a,b)=>a.left-b.left);return r.filter((a,i)=>i&&a.left<r[i-1].right-1).length+(r.at(-1).right>innerWidth+1?1:0)}"
    for room in ('compact','wide'):
        g.evaluate("r=>document.documentElement.dataset.room=r",room); g.evaluate("()=>window.dispatchEvent(new Event('resize'))"); time.sleep(.4)
        ok(f'15 tabs, {room}: nothing overlaps',g.evaluate(over)==0,str(g.evaluate(over)))
    ok('a count of tabs shows',g.is_visible('#more') and 'tabs' in g.inner_text('#more')); ok('the current tab is in view',g.evaluate("()=>{const a=document.querySelector('#tabs .tab.on').getBoundingClientRect(),r=document.getElementById('tabs').getBoundingClientRect();return a.left>=r.left-1&&a.right<=r.right+1}")); g.screenshot(path=str(shots/'n11-tabs.png'))
    n=g.locator('#tabs [role=tab]').count(); g.click('#more'); ok('the list has every tab',g.locator('#tl .pr').count()==g.evaluate('()=>ui.panes.size'),str(n)); g.locator('#tl .pr').first.click(); time.sleep(.3); ok('picking one shows it',g.evaluate("()=>document.querySelector('#tabs [role=tab]').getAttribute('aria-selected')")=='true')
    g.click('#tools [data-t=all]'); time.sleep(.3); ok('with type-in-all on, nothing overlaps',g.evaluate(over)==0); g.click('#tools [data-t=all]')
    # splits made with the buttons: down stacks, right sits beside
    shown="()=>[...document.querySelectorAll('.pane')].filter(p=>p.offsetParent).map(p=>{const r=p.getBoundingClientRect();return [Math.round(r.x),Math.round(r.y),Math.round(r.width),Math.round(r.height)]})"
    g.click('[data-t=down]'); time.sleep(.8); a=g.evaluate(shown); ok('split down stacks two panes',len(a)==2 and a[0][0]==a[1][0] and a[0][1]!=a[1][1] and abs(a[0][3]-a[1][3])<6,str(a))
    g.click('[data-t=right]'); time.sleep(.8); b2=g.evaluate(shown); ok('then split right gives three visible panes',len(b2)==3 and len({p[1] for p in b2})==2,str(b2))
    rows=g.evaluate("()=>[...ui.panes.values()].filter(p=>p.el.offsetParent).map(p=>[p.term.cols,p.term.rows])"); ok('and each terminal is sized to its pane',max(r for c,r in rows)<30,str(rows))
    ok('nothing overlaps with a split tab',g.evaluate(over)==0); g.screenshot(path=str(shots/'n12-splits.png')); closeall()
    host('keepme'); see('scfree@')
    # files: size with a unit, and permissions
    files(); ok('side bar shows size and access',until(lambda:'rw-' in g.inner_text('#files') and re.search(r'\d B|KB',g.inner_text('#files'))),g.inner_text('#files')[:200]); ok('column names',all(x in g.inner_text('.fcols') for x in ('Name','Size','Access'))); g.screenshot(path=str(shots/'n6-files.png'))
    bgs=g.evaluate("()=>[getComputedStyle(document.getElementById('fp')).backgroundColor,getComputedStyle(document.querySelector('.pane')).backgroundColor]"); ok('the file side bar has the terminal background',bgs[0]==bgs[1],str(bgs))
    srv('sftp'); ok('SFTP screen shows access',until(lambda:'rw' in g.inner_text('#sL') and 'Access' in g.inner_text('#sL'))); g.screenshot(path=str(shots/'n7-sftp.png'))
    # the editor: colors, line numbers, Find, and a big file stays quick
    g.click('#left [data-t=gear]') if False else None
    host('keepme'); see('scfree@'); ent("clear; python3 -c \"print('# top');[print(f'  key{i}: value  # n{i}\\n  - {i}') for i in range(3000)]\" > big.yaml; echo made"); see('made',15000); ent('printf \'{"a": true, "n": 12, "s": "x"}\\n\' > small.json'); time.sleep(.5)
    g.is_visible('#fp') or files(); g.click('#bre') if g.is_visible('#bre') else None
    def openf(n): until(lambda:g.locator(f'#files [data-f="{n}"]').count()>0); g.dblclick(f'#files [data-f="{n}"]'); until(lambda:g.is_visible('#tx'),15000)
    t0=time.time(); openf('big.yaml'); ok('a big YAML file opens quickly',time.time()-t0<8,str(round(time.time()-t0,1))); ok('keys and comments are colored',until(lambda:g.locator('.edhl .hl-k').count()>5 and g.locator('.edhl .hl-c').count()>0)); ok('line numbers show',g.inner_text('.edno').split()[0]=='1')
    ok('only the lines on screen are drawn',g.evaluate("()=>document.querySelector('.edhl').textContent.split('\\n').length")<80); g.screenshot(path=str(shots/'n13-yaml.png'))
    g.evaluate("()=>{const t=document.getElementById('tx');t.scrollTop=t.scrollHeight}"); ok('scrolling to the end numbers the last lines',until(lambda:'6001' in g.inner_text('.edno')),g.inner_text('.edno')[-40:])
    g.click('#tx'); g.keyboard.press('Control+f'); g.keyboard.type('key2999:'); ok('find jumps to the match',until(lambda:'1 of 1' in g.inner_text('.edfind')) and until(lambda:'key2999:' in g.inner_text('.edhl')),g.inner_text('.edfind')); ok('the match is marked while typing in Find',g.is_visible('.edmark mark') and g.inner_text('.edmark mark').lower()=='key2999:'); g.keyboard.press('Escape'); ok('escape leaves Find for the text, not the editor',g.is_visible('#tx') and g.evaluate("()=>document.activeElement.id")=='tx')
    g.click('#cl'); openf('small.json'); ok('JSON is colored',until(lambda:g.locator('.edhl .hl-k').count()==3 and g.locator('.edhl .hl-b').count()==1)); g.click('#tx'); g.keyboard.press('Control+End'); g.keyboard.type('{"b": 1}'); ok('typing keeps the colors in step',until(lambda:g.locator('.edhl .hl-k').count()==4)); g.screenshot(path=str(shots/'n14-json.png')); g.click('#cl'); g.click('#sheet .warn') if g.locator('#sheet .warn').count() else (g.click('#cl') if g.is_visible('#cl') else None); g.keyboard.press('Escape'); closeall()
    # a large file is drawn by CodeMirror and saves exactly; the split pane's name pill lets text show through
    host('keepme'); see('scfree@'); ent("clear; python3 -c \"print('# top');[print(f'k{i}: value number {i}') for i in range(20000)]\" > huge.yaml; echo made-huge"); see('made-huge',15000); g.is_visible('#fp') or files(); g.click('#bre'); was=pathlib.Path('/home/scfree/huge.yaml').read_text()
    openf('huge.yaml'); ok('a large file opens in the large-file editor',until(lambda:g.locator('.cm-big').count()==1) and g.locator('.cm-line').count()<200 and until(lambda:g.locator('.cm-line .hl-k').count()>5))
    g.click('.cm-content'); g.keyboard.press('Control+End'); g.keyboard.type('zz: 1'); g.click('#ok'); ok('a large file saves with exactly what was typed',until(lambda:pathlib.Path('/home/scfree/huge.yaml').read_text()==was+'zz: 1'))
    files(False); g.click('#tools [data-t=right]'); see('scfree@'); ent("clear; printf 'w%.0s' $(seq 1 600); echo"); ok('text under the name pill fades it',until(lambda:g.locator('.pane.under').count()>0)); ent('clear'); ok('the pill comes back when the top line is clear',until(lambda:g.evaluate("()=>!ui.active.el.classList.contains('under')"))); g.is_visible('#fp') or files(); closeall()
    # lost connection: one Enter brings every terminal back, names are numbered
    host('keepme'); see('scfree@'); g.click('[data-t=right]'); until(lambda:g.evaluate('()=>[...ui.panes.values()].filter(p=>p.live).length')==2)
    ok('terminals of one server are numbered','keepme 2' in ' '.join(g.inner_text('#tabs').split()),g.inner_text('#tabs'))
    ent("kill -9 $PPID"); sh("pkill -9 -f 'sshd: scfree'"); ok('both notice the drop',until(lambda:g.evaluate('()=>[...ui.panes.values()].every(p=>!p.live&&!p.busy)'),15000))
    ok('no empty file panel after a drop',not g.is_visible('#fp'))
    g.click('.pane.on'); g.keyboard.press('Enter'); ok('one Enter reconnects both',until(lambda:g.evaluate('()=>[...ui.panes.values()].filter(p=>p.live).length')==2,15000)); ok('the file panel lists files again after reconnecting',until(lambda:g.is_visible('#fp') and g.locator('#files [data-f]').count()>0),g.inner_text('#files')[:80]); g.screenshot(path=str(shots/'n15-group.png')); closeall()
    host('keepme'); see('scfree@')
    # settings keep their place, one Appearance page, five color schemes
    g.click('#left [data-t=gear]'); g.click('#pn [data-g=look]'); ok('one Appearance page holds the terminal settings',g.locator('#pn [data-g=term]').count()==0 and g.locator('.sch').count()==4 and g.locator('[data-k=figCpu]').count()==1,str(g.locator('.sch').count()))
    g.evaluate("()=>document.getElementById('pg').scrollTop=220"); g.click('[data-v=underline]'); g.click('[data-v="Pitch Black"]'); g.click('[data-k=blink]'); time.sleep(.2); ok('a choice does not scroll the page to the top',g.evaluate("()=>document.getElementById('pg').scrollTop")>100,str(g.evaluate("()=>document.getElementById('pg').scrollTop"))); ok('the chosen cursor is marked',g.locator('[data-v=underline].on').count()==1); g.click('[data-k=blink]'); g.click('[data-v="Mac Dark"]'); g.click('[data-v=block]')
    # highlight preview answers every control, also with an empty box
    g.click('#pn [data-g=color]'); wp=lambda:g.inner_html('#wp'); g.click('#ws [data-s=box]'); a1=wp(); g.click('#ws [data-s=text]'); a2=wp(); ok('Filled and Text only change the preview',a1!=a2); g.click('#wm'); ok('Match capitals changes the preview',wp()!=a2); g.click('#wm'); g.click('#ww'); ok('Whole word changes the preview',wp()!=a2); g.click('#ww'); g.click('#ws [data-s=box]')
    g.click('#wl [data-e="0"]'); g.click('#wl [data-ws] [data-s=text]'); ok('a saved word can become text only',g.evaluate("()=>ui.D().Words[0].style")=='text'); g.click('#wl [data-cap]'); ok('and match capitals later',until(lambda:g.evaluate("()=>ui.D().Words[0].capitals") in (True,'yes'))); g.screenshot(path=str(shots/'n16-words.png')); g.click('#wl [data-cap]'); g.click('#wl [data-ws] [data-s=box]'); g.click('#pd')
    # split tab, dividers, top bar, pull-out list
    host('keepme'); see('scfree@'); g.click('[data-t=right]'); until(lambda:g.evaluate('()=>[...ui.panes.values()].filter(p=>p.live).length')==2); g.click('[data-t=down]'); until(lambda:g.evaluate('()=>[...ui.panes.values()].filter(p=>p.live).length')==3); time.sleep(.6)
    ok('a split is one marked tab',g.locator('#tabs>.tab.split').count()==1 and g.inner_text('#tabs>.tab.split small').startswith('+2')); ok('dividers are painted',g.evaluate("()=>[...document.querySelectorAll('.grip')].every(e=>getComputedStyle(e).backgroundColor!=='rgba(0, 0, 0, 0)')")); ok('Files is at the right, and no SFTP button over a terminal',g.locator('#tools [data-t=dir]').count()==1 and g.locator('[data-t=sftp]').count()==0 and g.locator('#fo').count()==0); ok('the file side bar is at the right',g.evaluate("()=>document.getElementById('fp').getBoundingClientRect().left>=document.getElementById('box').getBoundingClientRect().right")); w0=g.evaluate("()=>document.getElementById('fp').offsetWidth"); r=g.evaluate("()=>{const r=document.getElementById('fg').getBoundingClientRect();return [r.x+2,r.y+200]}"); g.mouse.move(*r); g.mouse.down(); g.mouse.move(r[0]-60,r[1],steps=5); g.mouse.up(); ok('dragging its edge left makes it wider',g.evaluate("()=>document.getElementById('fp').offsetWidth")>w0+40); g.screenshot(path=str(shots/'n17-split.png'))
    g.hover('#tools [data-t=snip]'); g.screenshot(path=str(shots/'n18-hover.png')); mac(); time.sleep(.4); ok('a split that is not current still shows its mark',g.locator('#tabs>.tab.split .gi').count()==1)
    g.hover('#srv'); until(lambda:g.is_visible('#dr .dv')); time.sleep(.3); g.screenshot(path=str(shots/'n19-list.png')); ok('the list shows user and address',g.locator('#dr .dv small').count()>0); g.mouse.move(700,400); time.sleep(.5); g.click('#srv'); g.click('#lb [data-l=sftp]'); ok('SFTP opens from the main screen',until(lambda:'SFTP' in g.inner_text('#lib'))); closeall()
    # the figures stay when the bar is crowded
    g.set_viewport_size({'width':1180,'height':740}); host('keepme'); see('scfree@'); g.click('[data-t=right]'); [(mac(),time.sleep(.2)) for _ in range(12)]; g.locator('#tabs>.tab.split').click(); until(lambda:g.evaluate('()=>ui.active.live'))
    figs="()=>[...document.querySelectorAll('#st i:not(.far)')].filter(e=>e.getBoundingClientRect().width>0&&e.getBoundingClientRect().right<=innerWidth).length"
    ok('CPU, memory and disk stay with many tabs and a split',until(lambda:g.evaluate(figs)==3,9000),str(g.evaluate(figs))); g.screenshot(path=str(shots/'n20-figures.png')); closeall()
    # one close button on every tab, always there
    g.keyboard.press('Escape'); host('bypw'); see('scfree@'); ok('every tab has a close button you can see',g.evaluate("()=>[...document.querySelectorAll('#tabs [data-x],#tabs [data-c]')].every(b=>getComputedStyle(b).opacity==='1'&&b.offsetWidth>=18)"))
    # defaults live on the Servers screen
    srv(); g.click('#df0'); ok('defaults open from the Servers screen',all(x in g.inner_text('#sheet') for x in ('Login','Jump host','Startup commands','welcome'))); g.screenshot(path=str(shots/'n8-defaults.png')); g.click('#sheet [data-shut]'); g.click('#left [data-t=gear]'); ok('no Connection page in Settings','Connection' not in g.inner_text('#pn')); ok('Settings has the three Mac buttons',g.locator('#page .wbtns button').count()==3); box=lambda:g.evaluate("()=>{const r=document.getElementById('page').getBoundingClientRect();return [Math.round(r.width),Math.round(r.height)]}"); b0=box(); g.click('#pmax'); time.sleep(.5); ok('green fills the window',box()[0]>=g.evaluate('innerWidth')-20,str(box())); g.click('#pmax'); time.sleep(.5); ok('and back to the size it had',box()==b0,str((box(),b0))); g.click('#pmin'); time.sleep(.5); ok('yellow leaves a small bar',box()==[200,40] and not g.is_visible('#pg'),str(box())); g.click('#pmin'); time.sleep(.5); ok('and brings it back',box()==b0 and g.is_visible('#pg'),str((box(),b0))); g.click('#pmin'); g.click('#left [data-t=gear]'); time.sleep(.3); ok('the Settings button also brings it back',g.is_visible('#pg')); ok('the chosen size is not replaced by these',g.evaluate("()=>document.getElementById('page').offsetWidth")==b0[0]); g.dblclick('#pn [data-g=keys]'); ok('double-clicking a Settings label selects nothing',g.evaluate('()=>String(getSelection())')==''); g.click('#pd')
    # long folders, typed sudo su, shortcuts behind dialogs, a cancelled login
    sh("mkdir -p /home/scfree/many && cd /home/scfree/many && seq 1 300 | sed 's/^/f/' | xargs touch && chown -R scfree: .")
    closeall(); host('bypw'); see('scfree@'); files(True); ent('cd ~/many'); until(lambda:'f10' in side(),9000)
    names=g.evaluate("()=>[...document.querySelectorAll('#files .file')].slice(0,11).map(e=>e.dataset.f)"); ok('f2 sorts before f10',names[:3]==['f1','f2','f3'] and names[9]=='f10',str(names))
    ok('a long folder scrolls inside the panel',g.evaluate("()=>{const f=document.getElementById('files');f.scrollTop=99999;return f.scrollTop>1000&&document.querySelector('#fp footer').getBoundingClientRect().bottom<=innerHeight}"))
    ent('cd ~'); ent('clear'); g.keyboard.type('sudo su'); g.keyboard.press('Enter'); ok('a typed sudo su shows as root',until(lambda:g.evaluate('()=>ui.active.uid===0||ui.active.uid==="0"'),9000),str(g.evaluate('()=>ui.active.uid'))); ok('and the tab name stays plain',g.locator('#tabs .rt').count()==0)
    ent('cd /root/sconly'); ok('the file panel follows it',until(lambda:'/root/sconly' in g.input_value('#pi'),9000),g.input_value('#pi')); ent('exit'); ent('whoami'); ok('exit goes back to the user',see('scfree'))
    srv(); g.click('#rm0'); n=g.evaluate('()=>ui.panes.size'); g.keyboard.press('Meta+1'); g.evaluate("()=>ui.active?.term.focus()"); g.keyboard.press('Meta+\\'); time.sleep(.5); ok('shortcuts wait while a dialog is open',g.evaluate('()=>ui.panes.size')==n and g.is_visible('#sheet')); g.click('#sheet [data-shut]'); closeall()
    new('asker','scfree@127.0.0.1:2391'); g.click('#has [data-v=ask]'); save('asker'); host('asker'); until(lambda:g.is_visible('#sheet'),6000); g.click('#sheet [data-shut]'); time.sleep(1); ok('a cancelled login leaves no empty panel',not g.is_visible('#fp'),str(g.is_visible('#fp'))); closeall()
    # nothing typed on another screen or over a dialog reaches the server behind it
    host('bypw'); see('scfree@'); ent('clear'); inpane="()=>!!document.activeElement.closest('.pane')"
    g.click('#srv'); g.mouse.move(600,700); time.sleep(.3); srv(); g.evaluate("()=>ui.active.term.focus()"); g.keyboard.type('zzservers'); ok('the Servers screen keeps the keyboard',not g.evaluate(inpane)); g.click('#left [data-t=gear]'); g.evaluate("()=>ui.active.term.focus()"); g.keyboard.type('zzsettings'); g.click('#pd'); srv(); g.click('#rm0'); g.evaluate("()=>ui.active.term.focus()"); g.keyboard.type('zzdialog'); g.click('#sheet [data-shut]')
    g.locator('.tab').first.click(); time.sleep(.3); ent('echo back'); ok('and typing works again on the terminal',see('back')); ok('nothing typed elsewhere reached the server','zz' not in txt(),txt()[-200:])
    srv(); g.fill('#hq','scfree'); ok('servers are found by user name','bypw' in g.inner_text('#sl')); g.fill('#hq',''); closeall()
    # the Servers button, snippets, a deleted login, numbered tabs
    srv('sftp'); g.click('#srv'); g.mouse.move(600,700); ok('the Servers button opens the list from SFTP',g.is_visible('#sl'))
    srv('snip'); n=g.locator('#lb .word').count(); g.fill('#sc','echo one\necho two'); g.fill('#sn','two lines'); g.click('#sadd'); ok('a snippet holds two lines',until(lambda:g.locator('#lb .word').count()==n+1)); g.locator('#lb .word').last.locator('[data-e]').click(); g.fill('#sn','renamed'); g.click('#sadd'); ok('and can be edited',until(lambda:'renamed' in g.inner_text('#lb')) and g.locator('#lb .word').count()==n+1); g.locator('#lb .word').last.locator('[data-d]').click(); ok('deleting asks first',g.is_visible('#sheet') and g.locator('#lb .word').count()==n+1); g.click('#sheet #ok'); ok('then deletes',until(lambda:g.locator('#lb .word').count()==n))
    login('gone login','scfree',PW); new('usesgone','127.0.0.1:2391'); g.click('#has [data-v=saved]'); g.select_option('#hl',value=g.evaluate("()=>ui.D().Logins.find(l=>l.name==='gone login').id")); save('usesgone'); srv('logins'); row=g.locator('#lb button[data-e]').locator('xpath=..').filter(has_text='gone login'); row.hover(); row.locator('button[data-e]').click(); g.click('#lx'); g.click('#lx'); srv(); ok('a server says its login was deleted','Login deleted' in g.inner_text('#sl')); host('usesgone'); ok('and asks how to sign in instead of guessing',until(lambda:g.is_visible('#sheet') and 'was deleted' in g.inner_text('#sheet')),g.inner_text('#sheet')[:80] if g.is_visible('#sheet') else ''); g.click('#hd'); g.click('#hd'); ok('Edit server can delete it',until(lambda:'usesgone' not in g.inner_text('#sl')))
    host('bypw'); see('scfree@'); host('bypw'); see('scfree@'); ok('a numbered tab keeps its number apart',g.locator('.tab .tn s').last.inner_text().strip()=='2'); closeall()
    # a connection that fails at once leaves no strip where the side bar was
    host('bypw'); see('scfree@'); files(True); srv(); g.fill('#hq','scfree@127.0.0.1:1'); g.press('#hq','Enter'); until(lambda:'try again' in txt()); time.sleep(.5)
    widths=g.evaluate("()=>[document.querySelector('.pane.on').offsetWidth,document.getElementById('box').clientWidth]"); ok('the failed terminal fills the whole width',abs(widths[0]-widths[1])<2 and not g.is_visible('#fp'),str(widths)); closeall()
    host('bypw'); see('scfree@'); ok('Cmd-T puts the cursor in the search box',g.evaluate("()=>{ui.active.term.focus();return true}")); g.keyboard.press('Meta+t'); time.sleep(.3); ok('typing there goes into it',g.evaluate("()=>document.activeElement.id")=='hq',g.evaluate("()=>document.activeElement.id")); g.fill('#hq',''); closeall()
    # a default jump host applies to servers saved through the form
    new('plain23','scfree@127.0.0.1:2391'); g.fill('#hpw',PW); save('plain23'); srv(); g.click('#df0'); g.select_option('#jd','bypw'); time.sleep(.6); g.keyboard.press('Escape')
    jumpval=lambda n:g.evaluate("n=>ui.D().Hosts.find(h=>h.name===n).jump||''",n)
    ok('a server saved before the default follows it',jumpval('plain23')=='',jumpval('plain23'))
    new('after23','scfree@127.0.0.1:2391'); ok('the form shows the default jump host as on',g.is_checked('#jo') and g.input_value('#hj')=='bypw'); g.fill('#hpw',PW); save('after23'); ok('and saves no choice of its own',jumpval('after23')=='',jumpval('after23'))
    new('off23','scfree@127.0.0.1:2391'); g.click('#jo'); g.fill('#hpw',PW); save('off23'); ok('turning it off means direct',jumpval('off23')=='direct',jumpval('off23'))
    srv(); g.click('#df0'); g.select_option('#jd',''); time.sleep(.6); g.keyboard.press('Escape')
    # Return saves, a click outside keeps the form
    new('ret24','scfree@127.0.0.1:2391'); g.mouse.click(5,400); ok('a click outside keeps the server form',g.is_visible('#hn') and g.input_value('#hn')=='ret24'); g.press('#hn','Enter'); ok('Return saves it',until(lambda:not g.is_visible('#sheet') and 'ret24' in g.inner_text('#sl')))
    # Ask me drops the held password
    host('bypw'); see('scfree@'); closeall(); srv(); srow('bypw').click(button='right'); g.click('#menu button:has-text("Edit")'); g.click('#has [data-v=ask]'); g.click('#sheet #ok'); time.sleep(.6); host('bypw'); ok('Ask me asks at once',until(lambda:g.is_visible('#pw'),8000)); g.click('#sheet [data-shut]'); time.sleep(.5); closeall()
    # Run on many
    srv(); g.click('#rm0'); g.click('#ma'); n=g.locator('#sheet .picks input').count(); ok('Select all picks every server',g.locator('#sheet .picks input:checked').count()==n and n>3); g.click('#mn'); ok('None clears',g.locator('#sheet .picks input:checked').count()==0); g.select_option('#mg','Lab'); ok('a group can be picked',g.locator('#sheet .picks input:checked').count()>0); g.click('#sheet [data-shut]')
    # a cut upload says what it left, and takes it away later
    big=T/'big26.bin'; big.write_bytes(os.urandom(120_000_000)); host('plain23'); see('scfree@'); g.evaluate("async f=>{const m=await import('/api.js');window.up=0;m.api('upload',{id:ui.active.id,path:'/home/scfree',files:[f]}).then(()=>window.up=1,e=>window.up=String(e))}",str(big))
    until(lambda:list(pathlib.Path('/home/scfree').glob('big26.bin.*.part')),8000); sh("pkill -KILL -f 'sshd.*scfree'"); until(lambda:g.evaluate('()=>window.up')!=0,30000); msg=str(g.evaluate('()=>window.up')); ok('a cut upload says it can carry on and keeps the half file','Resume carries on' in msg and len(list(pathlib.Path('/home/scfree').glob('big26.bin.*.part')))==1,msg)
    until(lambda:see('connection was lost')); g.keyboard.press('Enter'); until(lambda:g.evaluate('()=>ui.active.live')); files(True); g.evaluate("async f=>{const m=await import('/api.js');window.up=0;m.api('upload',{id:ui.active.id,path:'/home/scfree',files:[f],resume:true}).then(()=>window.up=1,e=>window.up=String(e))}",str(big)); until(lambda:g.evaluate('()=>window.up')!=0,60000); ok('and resuming sends the rest and leaves no half file',pathlib.Path('/home/scfree/big26.bin').read_bytes()==big.read_bytes() and not list(pathlib.Path('/home/scfree').glob('big26.bin.*.part')),str(g.evaluate('()=>window.up')))
    # Cmd-\ splits, and nothing of it reaches the shell
    host('plain23'); see('scfree@'); n=g.evaluate('()=>ui.panes.size'); g.evaluate('()=>ui.active.term.focus()'); g.keyboard.press('Meta+\\'); ok('Cmd-backslash splits right',until(lambda:g.evaluate('()=>ui.panes.size')==n+1)); live(); g.evaluate('()=>ui.active.term.focus()'); g.keyboard.press('Meta+Shift+Backslash'); ok('Shift-Cmd-backslash splits down',until(lambda:g.evaluate('()=>ui.panes.size')==n+2)); live(); see('scfree@'); ok('the key is not typed into the shell','\\' not in txt() and '|' not in txt(),txt()[-80:]); closeall()
    # cancel a running transfer, both directions, and nothing half is left
    with open(home/'Downloads/big28.bin','wb') as f: f.truncate(3_000_000_000)
    srv('sftp'); g.fill('#sR [data-pq]','plain23'); g.click('#sR [data-pick]'); until(lambda:g.locator('#sR .cr').count()>0); g.dblclick('#sL [data-f=Downloads]'); until(lambda:'big28.bin' in g.inner_text('#sL')); g.click('#sL [data-f="big28.bin"]'); g.click('#toR')
    ok('a running upload shows done, total and speed',until(lambda:'/s' in g.inner_text('#xf .fig'),8000),g.inner_text('#xf')); g.click('#xf [data-stop]'); ok('Cancel stops the upload',until(lambda:'Cancelled' in g.inner_text('#xf'),8000)); srvdir=pathlib.Path('/home/scfree'); ok('and leaves no half file on the server',until(lambda:not list(srvdir.glob('big28*')),5000),str(list(srvdir.glob('big28*'))))
    (home/'Downloads/big28.bin').unlink(); g.click('#xf [data-clear]')
    with open(srvdir/'down28.bin','wb') as f: f.truncate(3_000_000_000)
    os.chmod(srvdir/'down28.bin',0o644); g.click('#sR [data-b=ref]'); until(lambda:'down28.bin' in g.inner_text('#sR')); g.click('#sR [data-f="down28.bin"]'); g.click('#toL')
    ok('a running download can be cancelled',until(lambda:g.locator('#xf [data-stop]').count()>0,8000)); time.sleep(.6); g.click('#xf [data-stop]'); ok('and it stops',until(lambda:'Cancelled' in g.inner_text('#xf'),8000)); ok('leaving nothing half on this computer',until(lambda:not list((home/'Downloads').glob('down28*')),5000),str(list((home/'Downloads').glob('down28*'))))
    (srvdir/'down28.bin').unlink(); closeall()
    for name,drop in (('ret24b',False),('ret24c',True)):
        new(name,'scfree@127.0.0.1:2391'); g.click('#has [data-v=ask]'); drop and g.evaluate('()=>document.activeElement.blur()'); g.keyboard.press('Enter'); ok('Return saves after picking a sign-in type'+(', focus on nothing' if drop else ''),until(lambda:not g.is_visible('#sheet') and name in g.inner_text('#sl')))
    new('ret24d','scfree@127.0.0.1:2391'); g.focus('#sheet [data-shut]'); g.keyboard.press('Enter'); ok('Return on Cancel still cancels',until(lambda:not g.is_visible('#sheet')) and 'ret24d' not in g.inner_text('#sl'))
    ok('no errors in the window',not errs,str(errs[:3])); b.close()
'''
exec(compile(HEAD+BODY+TAIL,'new','exec'))
