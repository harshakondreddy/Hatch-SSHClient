# Red ring on production, log search, links through a server, the dot for a finished command, and coming back
# to the same folder after a lost connection. Needs what ui.py needs.
import pathlib
SRC=(pathlib.Path(__file__).parent/'ui.py').read_text(); HEAD=SRC[:SRC.index("    ok('empty list offers")]; TAIL=SRC[SRC.index("finally:"):]
BODY=r'''
    def add(name,group,root=False):
        srv(); g.click('#ns'); g.fill('#hn',name); g.fill('#ha','scfree@127.0.0.1:2391'); g.fill('#hg',group); root and g.click('#sheet label:has-text("sudo su")'); g.click('#sheet #ok'); until(lambda:name in g.inner_text('#sl'))
    def api(cmd,a={}): return g.evaluate("async ([c,a])=>{const m=await import('/api.js');try{return {ok:await m.api(c,a)}}catch(e){return {err:String(e)}}}",[cmd,a])
    def trust():
        for _ in range(10):
            if g.is_visible('#sheet') and 'First time' in g.inner_text('#sheet'): g.click('#sheet #ok'); break
            time.sleep(.2)
    ready=lambda: until(lambda:g.evaluate('()=>ui.active.live&&ui.active.ready===true'),15000)
    def closeall():
        while g.evaluate('()=>ui.panes.size'):
            g.evaluate("()=>window.uiEvent({ev:'menu',id:'close'})"); time.sleep(.2); g.is_visible('#sheet .warn') and g.click('#sheet .warn')
    add('web','Lab'); add('db','Production'); add('boss','Lab',True)
    host('web'); trust(); ready(); host('db'); ready()
    cls=lambda n: g.locator('#tabs .tab').filter(has_text=n).get_attribute('class')
    ok('a production tab has the red ring','isprod' in cls('db') and 'isprod' not in cls('web'),cls('db')+' | '+cls('web'))
    red=g.locator('#tabs .tab').filter(has_text='db').evaluate('e=>getComputedStyle(e).boxShadow'); ok('and the ring is drawn','inset' in red,red); g.screenshot(path=str(shots/'six-prod.png'))
    g.click('#tools [data-t=right]'); ready(); g.locator('#tabs .tab.split.on').click(); ok('the split map marks the production panes',until(lambda:g.locator('#pop .mt.isprod').count()==2),str(g.locator('#pop .mt').count())); g.screenshot(path=str(shots/'six-map.png')); g.keyboard.press('Escape'); closeall()

    # a long command in a tab you left
    host('web'); ready(); host('db'); ready(); tab('web'); ent('sleep 12'); tab('db'); time.sleep(5); ok('no dot while it still runs','done' not in cls('web'),cls('web'))
    ok('a dot when the long command ends',until(lambda:'done' in cls('web'),12000),cls('web')); g.screenshot(path=str(shots/'six-dot.png'))
    tab('web'); ok('and it goes once you look',until(lambda:'done' not in cls('web')),cls('web'))
    ent('true'); tab('db'); time.sleep(1.5); ok('a short command leaves none','done' not in cls('web'),cls('web'))

    # search in the saved logs
    tab('web'); ent('echo needle-$((40+2))'); see('needle-42')
    g.click('#left [data-t=gear]'); g.click('#pn [data-g=logs]'); g.fill('#lq','NEEDLE-42'); ok('search finds a line in the logs, in any capitals',until(lambda:'needle-42' in g.inner_text('#loghits')),g.inner_text('#pg')[:200]); g.screenshot(path=str(shots/'six-search.png'))
    g.locator('#loghits [data-v]').first.click(); ok('and opens that log',until(lambda:g.is_visible('#kout') and 'needle-42' in g.inner_text('#kout'))); g.keyboard.press('Escape')
    g.fill('#lq','nothing-like-this'); ok('and says when there is nothing',until(lambda:'Nothing found' in g.inner_text('#loghits'))); g.fill('#lq',''); ok('an empty box lists the logs again',until(lambda:g.is_visible('#ll') and not g.is_visible('#loghits'))); g.click('#pd')

    # links: a web server that only listens on the server's own localhost
    tab('web'); ent('cd /tmp; mkdir -p six; echo through-the-tunnel > six/page; (cd six; nohup python3 -m http.server 2477 --bind 127.0.0.1 >/dev/null 2>&1 &)'); time.sleep(1.5)
    ent('clear; echo http://localhost:2477/page'); see('localhost:2477'); time.sleep(.5)
    at=g.evaluate("()=>{const p=ui.active,t=p.term,r=p.el.querySelector('.xterm-screen').getBoundingClientRect(),w=r.width/t.cols,h=r.height/t.rows;for(let y=0;y<t.rows;y++){const s=t.buffer.active.getLine(t.buffer.active.viewportY+y).translateToString(true);if(s.startsWith('http://localhost'))return [r.x+w*9,r.y+h*(y+.5)]}}")
    hid=g.evaluate("()=>ui.D().Hosts.find(h=>h.name==='web').id")
    g.mouse.move(*at); time.sleep(.4); g.keyboard.down('Meta'); g.mouse.down(); g.mouse.up(); g.keyboard.up('Meta')
    ok('Cmd-click on a server localhost link goes through the server',until(lambda:'Opened through web' in g.inner_text('#toast')),g.inner_text('#toast'))
    url=api('link',{'host':hid,'url':'http://localhost:2477/page'}).get('ok',{}).get('url',''); got=sh(f'curl -s --max-time 5 {url}').stdout if url else ''; ok('through a tunnel on another local port','through-the-tunnel' in got and ':2477' not in url,url+' '+got)
    sh("cd /tmp/six; nohup python3 -m http.server 2478 --bind 127.0.0.2 >/dev/null 2>&1 &"); time.sleep(1)
    r=api('link',{'host':hid,'url':'http://127.0.0.1:1/x'}); ok('a loopback address always goes through the server',r.get('ok',{}).get('through') is True,str(r))
    r=api('link',{'host':hid,'url':'ftp://a/b'}); ok('other kinds of link are refused','err' in r,str(r))
    closeall(); time.sleep(.6); ok('the tunnel goes with the last terminal',sh(f'curl -s --max-time 3 {url}').returncode!=0,url)

    # a lost connection: back to root and to the folder
    drop=lambda: sh("pkill -KILL -f '^sshd: scfre[e]'")
    def back(folder,uid):
        return until(lambda:g.evaluate('()=>ui.active.live&&ui.active.cwd')==folder and g.evaluate('()=>ui.active.uid')==uid,20000)
    where=lambda: str(g.evaluate('()=>[ui.active.cwd,ui.active.uid,ui.active.live]'))
    host('web'); ready(); ent('cd /var/log'); until(lambda:g.evaluate('()=>ui.active.cwd')=='/var/log'); uid=g.evaluate('()=>ui.active.uid'); drop()
    until(lambda:not g.evaluate('()=>ui.active.live')); ok('it reconnects by itself and returns to the folder',back('/var/log',uid),where())
    ent('sudo su'); until(lambda:g.evaluate('()=>ui.active.uid')==0); ent('cd /usr/share'); until(lambda:g.evaluate('()=>ui.active.cwd')=='/usr/share'); drop()
    until(lambda:not g.evaluate('()=>ui.active.live')); ok('after sudo su typed by hand: root again, same folder',back('/usr/share',0),where()); closeall()
    host('boss'); until(lambda:g.evaluate('()=>ui.active.uid')==0,15000); ready(); ent("mkdir -p \"/tmp/it's here\"; cd \"/tmp/it's here\""); until(lambda:g.evaluate('()=>ui.active.cwd')=="/tmp/it's here"); drop()
    until(lambda:not g.evaluate('()=>ui.active.live')); ok('a server set to root returns too, odd folder names included',back("/tmp/it's here",0),where()); closeall()
    # printed text must not get anything typed after a reconnect
    host('web'); ready()
    g.evaluate("()=>ui.active.term.write('\\x1b]7;file://h/%15id%0D\\x07')"); time.sleep(.4)
    ok('a printed folder name with control characters is ignored',g.evaluate('()=>ui.active.cwd')=='',where()); closeall()
    # a pod shell or log tab (a local terminal that runs one command) comes back as itself
    g.evaluate("()=>ui.connect('local',{name:'pod-x',again:true,run:'echo ran-$((20+3))'})"); ok('the command runs',see('ran-23',15000))
    g.locator('#tabs .tab').filter(has_text='pod-x').click(button='right'); g.locator('#menu button').filter(has_text='Duplicate tab').click()
    ok('its copy runs the command too, under the same name',until(lambda:g.evaluate("()=>[...ui.panes.values()].filter(p=>p.name==='pod-x'||p.label==='pod-x').length")==2 and 'ran-23' in g.evaluate('()=>ui.text()'),15000))
    ready_=until(lambda:g.evaluate('()=>ui.active.live')); ent('clear; exit'); until(lambda:not g.evaluate('()=>ui.active?.live'),8000)
    if g.evaluate('()=>ui.panes.size')==2 and not g.evaluate('()=>ui.active.live'):
        g.keyboard.press('Enter'); ok('and Enter after it ended runs it again',see('ran-23',15000))
    closeall()
    # many terminals to one server opened together: they spread over several connections
    host('web'); ready(); g.evaluate("()=>{const h=ui.active.host;for(let i=0;i<24;i++)ui.connect(h)}")
    ok('25 terminals to one server opened at once all connect',until(lambda:g.evaluate('()=>[...ui.panes.values()].filter(p=>p.live).length')==25,40000),str(g.evaluate('()=>[...ui.panes.values()].filter(p=>p.live).length'))); closeall()
    sh("pkill -f 'http.server 247[78]'")
    ok('no errors in the window',not errs,str(errs[:3])); b.close()
'''
exec(compile(HEAD+BODY+TAIL,'six','exec'))
