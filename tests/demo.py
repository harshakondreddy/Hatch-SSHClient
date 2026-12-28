# Parts of the approved design that the other files do not reach: Open all, picking several servers,
# dragging to a group, Reconnect, snippet fill in, bold text, Telnet and SCP from the form. Needs what ui.py needs.
import pathlib
SRC=(pathlib.Path(__file__).parent/'ui.py').read_text(); HEAD=SRC[:SRC.index("    ok('empty list offers")]; TAIL=SRC[SRC.index("finally:"):]
BODY=r'''
    def add(name,group,user='scfree'):
        srv(); g.click('#ns'); g.fill('#hn',name); g.fill('#ha',user+'@127.0.0.1:2391'); g.fill('#hg',group); g.click('#sheet #ok'); until(lambda:name in g.inner_text('#sl'))
    panes=lambda:g.evaluate('()=>ui.panes.size'); live=lambda:g.evaluate('()=>[...ui.panes.values()].filter(p=>p.live).length')
    def trust():
        for _ in range(12):
            if g.is_visible('#sheet') and 'First time' in g.inner_text('#sheet'): g.click('#sheet #ok'); time.sleep(.3)
            else: time.sleep(.25)
    def closeall():
        for _ in range(40):
            if not panes(): break
            g.is_visible('#lib') and g.keyboard.press('Escape'); g.evaluate("()=>window.uiEvent({ev:'menu',id:'close'})"); time.sleep(.2); g.is_visible('#sheet .warn') and g.click('#sheet .warn')
    head=lambda x:g.locator('#sl h4').filter(has=g.locator(f'button[data-g="{x}"]'))
    for n,gr in (('one','Alpha'),('two','Alpha'),('three','Beta')): add(n,gr)
    srv(); head('Alpha').locator('[data-ga]').click(); trust(); ok('Open all connects every server of a group',until(lambda:live()==2),str(live()))
    closeall()
    srv(); srow('one').click(modifiers=['Meta']); srow('three').click(modifiers=['Meta']); ok('Command-click picks several',g.is_visible('#picked') and '2 selected' in g.inner_text('#picked'))
    g.click('#picked [data-o=split]'); trust(); ok('and connects them side by side in one tab',until(lambda:live()==2) and g.locator('#tabs .tab').count()==1 and g.locator('.pane:visible').count()==2,str((live(),g.locator('#tabs .tab').count())))
    # both drop, one button brings both back
    sh("pkill -KILL -f '^sshd: scfre[e]'"); ok('a lost pair offers one Reconnect',until(lambda:g.is_visible('#again') and '2' in g.inner_text('#again')),g.inner_text('#tools'))
    g.click('#again'); ok('and it brings both back',until(lambda:live()==2,15000),str(live())); closeall()
    srv(); a=srow('three').bounding_box(); t=head('Alpha').bounding_box(); g.mouse.move(a['x']+40,a['y']+a['height']/2); g.mouse.down(); g.mouse.move(t['x']+40,t['y']+t['height']/2,steps=10); g.mouse.up()
    ok('dragging a server onto a group moves it',until(lambda:g.evaluate("()=>ui.D().Hosts.find(h=>h.name==='three').group")=='Alpha'),str(g.evaluate("()=>ui.D().Hosts.map(h=>[h.name,h.group])")))
    g.evaluate("()=>document.activeElement.blur()")
    # snippets with a blank to fill in
    mine=lambda:g.locator('#lb .word').filter(has_text='fill me')
    srv('snip'); g.fill('#sc','echo got-{word}'); g.fill('#sn','fill me'); g.click('#sadd'); until(lambda:'fill me' in g.inner_text('#lb'))
    host('one'); trust(); until(lambda:g.evaluate('()=>ui.active.ready===true'))
    srv('snip'); mine().locator('[data-pp]').click(); ok('a snippet with a blank asks for it',until(lambda:g.is_visible('#sheet [data-n=word]'))); g.fill('#sheet [data-n=word]','pasted'); g.click('#sheet #ok'); time.sleep(.8)
    ok('Paste puts it on the line without running it',see('echo got-pasted') and txt().count('got-pasted')==1,str(txt().count('got-pasted'))); g.keyboard.press('Control+c')
    srv('snip'); mine().locator('[data-r]').click(); g.fill('#sheet [data-n=word]','ran'); g.click('#sheet #ok'); ok('Run runs it',until(lambda:txt().count('got-ran')>=2),txt()[-200:])
    g.click('#left [data-t=gear]'); g.click('#pn [data-g=look]'); g.click('[data-k=bold]'); g.click('#pd'); ok('bolder text applies to the open terminal',until(lambda:g.evaluate('()=>ui.active.term.options.fontWeight')=='600'))
    # the two choices under More
    srv(); g.click('#ns'); g.click('#sheet summary'); g.fill('#hn','old box'); g.fill('#ha','127.0.0.1'); g.select_option('#hy','telnet'); g.click('#sheet #ok'); ok('Telnet can be chosen in the form',until(lambda:g.evaluate("()=>ui.D().Hosts.find(h=>h.name==='old box')?.proto")=='telnet'))
    srv(); g.click('#ns'); g.click('#sheet summary'); g.fill('#hn','scp box'); g.fill('#ha','scfree@127.0.0.1:2391'); g.select_option('#hz','scp'); g.click('#sheet #ok'); ok('SCP can be chosen in the form',until(lambda:g.evaluate("()=>ui.D().Hosts.find(h=>h.name==='scp box')?.files")=='scp'))
    # reconnect by itself, only when the setting is on and only for network trouble
    closeall(); srv(); g.click('#ns'); g.fill('#hn','nobody home'); g.fill('#ha','scfree@127.0.0.1:2388'); g.click('#sheet #ok'); until(lambda:'nobody home' in g.inner_text('#sl'))
    g.click('#left [data-t=gear]'); g.click('#pn [data-g=look]'); ok('reconnecting is on for a new setup',g.is_checked('[data-k=again]')); g.click('[data-k=again]'); g.click('#pd')
    host('nobody home'); until(lambda:'Press Enter to try again' in txt()); ok('with the setting off nothing retries','Trying again' not in txt(),txt()[-200:]); closeall()
    g.click('#left [data-t=gear]'); g.click('#pn [data-g=look]'); g.click('[data-k=again]'); g.click('#pd')
    host('nobody home'); ok('a refused connection is tried again',until(lambda:'Trying again in 3 s (1 of 10)' in txt()),txt()[-200:]); ok('and again, waiting longer',until(lambda:'(2 of 10)' in txt(),9000),txt()[-200:])
    g.keyboard.press('Escape'); ok('Esc stops it',until(lambda:'Stopped. Press Enter' in txt()),txt()[-200:]); time.sleep(6); ok('and it stays stopped','(3 of 10)' not in txt()); closeall()
    host('one'); trust(); until(lambda:g.evaluate('()=>ui.active.ready===true')); sh("pkill -KILL -f '^sshd: scfre[e]'")
    ok('a dropped connection comes back by itself',until(lambda:'Trying again' in txt() and g.evaluate('()=>ui.active.live'),20000),txt()[-300:]); closeall()
    # one tab dragged onto another tab goes into its split view
    closeall(); g.click('#left [data-t=gear]'); g.click('#pn [data-g=look]'); g.is_checked('[data-k=again]') and g.click('[data-k=again]'); g.click('#pd')
    for n in ('one','two','three'): host(n); trust(); until(lambda:g.evaluate('()=>ui.active.ready===true'))
    tab=lambda i:g.locator('#tabs .tab').nth(i).bounding_box(); shape=lambda:g.evaluate('()=>ui.tabs().map(t=>t.ids.length)') if g.evaluate('()=>!!ui.tabs()[0].ids') else None
    count=lambda:g.locator('#tabs .tab').count(); shown=lambda:g.locator('.pane:visible').count()
    def pick(i): a=tab(i); g.mouse.move(a['x']+30,a['y']+a['height']/2); g.mouse.down()
    def over(i): a=tab(i); g.mouse.move(a['x']+a['width']/2,a['y']+a['height']/2,steps=8)
    pick(0); over(1); g.mouse.up(); ok('a tab dropped on the middle of a tab joins it',until(lambda:count()==2 and shown()==2),str((count(),shown())))
    pick(1); over(0); time.sleep(.8); ok('resting on a tab opens it during the drag',shown()==2,str(shown()))
    ok('and nothing outlines the whole tab strip',g.evaluate("()=>getComputedStyle(document.getElementById('tabs')).boxShadow")=='none')
    B=g.locator('#box').bounding_box(); g.mouse.move(B['x']+B['width']*.25,B['y']+B['height']*.9,steps=10); g.mouse.up()
    ok('and it can be placed inside that split view',until(lambda:count()==1 and shown()==3),str((count(),shown())))
    g.locator('#tabs .tab.split small.more').click(); time.sleep(.6); ok('a quick click on +1 lists the terminals and keeps the list',g.is_visible('#pop .map'))
    g.keyboard.press('Escape'); g.mouse.move(B['x']+B['width']/2,B['y']+B['height']/2); g.locator('#tabs .tab.split small.more').hover(); ok('resting on +1 opens the list',until(lambda:g.is_visible('#pop .map')))
    g.mouse.move(B['x']+B['width']/2,B['y']+B['height']*.95); ok('and moving away closes it',until(lambda:not g.is_visible('#pop .map')))
    tags=lambda:g.evaluate("()=>[...document.querySelectorAll('.pane')].filter(p=>p.getClientRects().length).map(p=>{const t=p.querySelector('.pname');return [t.innerText.trim(),+getComputedStyle(t).opacity>0]})")
    ok('every pane of a split shows its name',len(tags())>1 and all(n and v for n,v in tags()),str(tags()))
    g.click('#left [data-t=gear]'); g.click('#pn [data-g=color]'); g.fill('#wt','done'); g.click('#wa'); g.click('#wl [data-ed]'); g.fill('#wt','done, completed'); g.click('#wa')
    ok('a highlight word can be edited into several',until(lambda:g.evaluate("()=>ui.D().Words.map(w=>w.text)")==['done, completed']) or g.evaluate("()=>ui.D().Words.map(w=>w.text)").count('done, completed')==1 and 'done' not in g.evaluate("()=>ui.D().Words.map(w=>w.text)"),str(g.evaluate("()=>ui.D().Words.map(w=>w.text)"))); g.click('#pd')
    ok('the system of a server is found and shown',until(lambda:g.evaluate("()=>ui.D().Hosts.find(h=>h.name==='one').os")=='ubuntu'),str(g.evaluate("()=>ui.D().Hosts.map(h=>[h.name,h.os])"))); closeall(); srv(); ok('with a badge in the list',g.locator('#sl .os').count()>0)
    g.click('#left [data-t=gear]'); g.click('#pn [data-g=look]')
    size=lambda v:(g.fill('#fr',str(v)),time.sleep(.4),(g.locator('#prev').bounding_box()['height'],g.locator('#fr').bounding_box()['y']))[2]
    small,big=size(9),size(22); ok('the size bar stays in place while the size changes',small==big,str((small,big)))
    ok('bright colors are not the plain ones',g.evaluate("()=>{const c=ui.active?.term.options.theme;return !c||c.brightGreen!==c.green}")); g.click('#pd')
    ok('no errors in the window',not errs,str(errs[:3])); b.close()
'''
exec(compile(HEAD+BODY+TAIL,'demo','exec'))
