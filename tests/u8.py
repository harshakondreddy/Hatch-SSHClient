import pathlib,sys; sys.path.insert(0,str(pathlib.Path(__file__).parent)); from common import run
run(r'''
    servers([H1('a','alpha'),H1('b','beta')]); conn('a'); trust(); until(lambda:live()==1); closeall()
    TEXT="()=>{const t=popup.term,b=t.buffer.active,L=[];for(let y=0;y<b.length;y++)L.push(b.getLine(y).translateToString(true));return L.join(String.fromCharCode(10)).trimEnd()}"
    MAIN="()=>{const t=ui.active.term,b=t.buffer.active,L=[];for(let y=0;y<b.length;y++)L.push(b.getLine(y).translateToString(true));return L.join(String.fromCharCode(10)).trimEnd()}"
    ready=lambda:until(lambda:g.evaluate('()=>ui.active.ready===true'),15000)
    def gone(w,s=10):
        for _ in range(int(s*5)):
            if w.is_closed(): return True
            g.wait_for_timeout(200)
        return w.is_closed()
    def popout():
        with g.context.expect_page() as p:
            g.click('#tabs>.tab.on', button='right'); g.click('#menu button:has-text("Move to own window")')
        w=p.value; w.wait_for_function('window.popup',timeout=15000); w.set_viewport_size({'width':900,'height':560}); time.sleep(.8); return w
    def view():
        conn('a'); ready(); ent('printf "\\033[31mred\\033[0m before-moving\\n"'); ready()
        w=popout(); errs=[]; w.on('pageerror',lambda e:errs.append(str(e)))
        ok('the new window has the history',until(lambda:'before-moving' in w.evaluate(TEXT),5000),w.evaluate(TEXT)[-200:])
        ok('the main window says where it went',g.locator('.pane .away:visible').count()==1); look_at('away')
        ok('the history is still on screen in the new window',w.evaluate("()=>{const t=popup.term,b=t.buffer.active;for(let y=b.viewportY;y<b.viewportY+t.rows;y++)if(b.getLine(y)?.translateToString(true)==='red before-moving')return true;return false}"))
        w.keyboard.type('stty size; echo typed-there\n'); ok('typing in the new window works',until(lambda:'\ntyped-there' in w.evaluate(TEXT),8000))
        rows,cols=g.evaluate("()=>[0,0]"); size_=w.evaluate("()=>[popup.term.rows,popup.term.cols]"); ok('the server got the new window size',f'{size_[0]} {size_[1]}' in w.evaluate(TEXT),str(size_))
        ok('the main window keeps receiving, at the same size',until(lambda:'\ntyped-there' in g.evaluate(MAIN),5000) and g.evaluate("()=>[ui.active.term.rows,ui.active.term.cols]")==size_)
        g.click('#box',position={'x':30,'y':30}); g.keyboard.type('echo from-hidden\n'); time.sleep(1); ok('keys at the hidden terminal do nothing','from-hidden' not in w.evaluate(TEXT))
        w.keyboard.type('sleep 4\n'); ok('the main window knows a command is running there',until(lambda:g.evaluate('()=>ui.active.since>0'),3000)); g.keyboard.press('Control+c'); time.sleep(1); ok('nor do Ctrl keys','^C' not in w.evaluate(TEXT),w.evaluate(TEXT)[-80:]); ready()
        w.screenshot(path=str(pathlib.Path(shots)/'window.png'))
        w.evaluate("()=>popup.paste('echo p1\\necho p2\\n')"); ok('pasting lines asks first',w.locator('#ask:visible').count()==1 and '\np1' not in w.evaluate(TEXT)); w.click('#yes'); ok('and then pastes, waiting for Enter as bash does',until(lambda:'echo p2' in w.evaluate(TEXT),8000),w.evaluate(TEXT)[-120:]); w.keyboard.press('Enter'); ok('both lines run',until(lambda:'\np2' in w.evaluate(TEXT),8000),w.evaluate(TEXT)[-120:])
        w.close(); ok('closing the window brings it back',until(lambda:g.locator('.pane .away').count()==0,8000)); time.sleep(.8)
        ent('echo back-home; stty size'); ok('with everything typed there',until(lambda:(lambda t:'\nback-home' in t and '\ntyped-there' in t and '\np2' in t)(g.evaluate(MAIN)),8000),repr(g.evaluate(MAIN)[-600:])+str(g.evaluate("()=>[ui.active.name,ui.active.live,!!ui.active.popped,document.activeElement.className]")))
        ok('and its own size again',g.evaluate("()=>[ui.active.term.rows,ui.active.term.cols]")!=size_); ok('no errors in the new window',not errs,str(errs[:3]))
    NUMS="()=>{const b=popup.term.buffer.active,n=[];for(let y=0;y<b.length;y++){const m=/^N(\\d+)$/.exec(b.getLine(y).translateToString(true));if(m)n.push(+m[1])}return n}"
    def busy():
        conn('a'); ready(); bad=[]
        for i in range(3):
            ent('seq -f N%g 1 400000'); time.sleep(.3); w=popout(); until(lambda:w.evaluate(NUMS)[-1:]==[400000],60000); n=w.evaluate(NUMS)
            bad+=[(n[k],n[k+1]) for k in range(len(n)-1) if n[k+1]!=n[k]+1]+([] if n[-1:]==[400000] else [('end',n[-1:])])
            w.close(); until(lambda:g.locator('.pane .away').count()==0,8000); time.sleep(.5); ent('clear'); ready()
        ok('nothing is lost when a busy terminal moves out',not bad,str(bad[:4]))
    def fullscreen():
        conn('a'); ready(); ent('seq 1 200'); ready(); ent('less /etc/services'); time.sleep(1); w=popout(); ok('a full screen program comes along','service' in w.evaluate(TEXT).lower(),w.evaluate(TEXT)[:100]); w.keyboard.press('q')
        ok('and the history is there when it ends',until(lambda:'\n150\n' in w.evaluate(TEXT),5000),w.evaluate(TEXT)[-120:]); w.close(); until(lambda:g.locator('.pane .away').count()==0,8000)
    def button():
        conn('a'); ready(); w=popout(); g.evaluate("async()=>{const m=await import('/api.js');await m.api('init')}"); g.click('.pane .away [data-w=back]'); ok('Bring it back closes the window',gone(w) and g.locator('.pane .away').count()==0)
    def ended():
        conn('a'); ready(); w=popout(); w.keyboard.type('exit\n'); ok('exit in that window ends it in both',gone(w) and until(lambda:g.locator('.pane .away').count()==0,5000))
    def lost():
        conn('a'); ready(); w=popout(); sh('pkill -KILL -u scfree'); ok('a lost connection brings it back to say so',gone(w,25) and until(lambda:'connection was lost' in g.evaluate(MAIN),10000),g.evaluate(MAIN)[-200:] if live() else '')
    def closing():
        conn('a'); ready(); w=popout(); g.click('#tabs>.tab.on button'); time.sleep(.5)
        if g.is_visible('#sheet .main'): g.click('#sheet .main')
        ok('closing the tab closes its window',gone(w))
    for n,f in (('second view',view),('busy',busy),('full screen',fullscreen),('bring back',button),('exit',ended),('lost connection',lost),('close tab',closing)): part(n,f)
    b.close()
''','u8')
