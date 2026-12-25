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
        while panes():
            g.evaluate("()=>window.uiEvent({ev:'menu',id:'close'})"); time.sleep(.2); g.is_visible('#sheet .warn') and g.click('#sheet .warn')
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
    ok('no errors in the window',not errs,str(errs[:3])); b.close()
'''
exec(compile(HEAD+BODY+TAIL,'demo','exec'))
