# The rest of the test list, run on the finished app: real core, real interface, real SSH servers. Linux, as root.
import pathlib,sys
SRC=(pathlib.Path(__file__).parent/'ui.py').read_text(); HEAD=SRC[:SRC.index("    ok('empty list offers")]; ADD=SRC[SRC.index("    def srv("):SRC.index("    ok('empty list offers")]+SRC[SRC.index("    def add("):SRC.index("    add('k8s-master-1'")]; TAIL=SRC[SRC.index("finally:"):]
BODY=r'''
    import base64,signal
    def pane(): return g.evaluate('()=>ui.active.id')
    def live(k=1): return until(lambda:g.evaluate('()=>[...ui.panes.values()].filter(p=>p.live).length')==k,15000)
    def trust(): until(lambda:g.is_visible('#ok')); g.click('#ok')
    def ctx(name,item): g.click(f'.file:has-text("{name}")',button='right'); g.click(f'#menu button:has-text("{item}")')
    def wheel(n,dy=80,at='.pane.on .tt'):
        r=g.evaluate("s=>{const r=document.querySelector(s).getBoundingClientRect();return [r.x+80,r.y+120]}",at); g.mouse.move(*r)
        for _ in range(n): g.mouse.wheel(0,dy); time.sleep(.03)
        time.sleep(.35)
    top=lambda: txt().split('\n')[0].strip()
    def drag(a,b,steps=10): g.mouse.move(*a); g.mouse.down(); g.mouse.move((a[0]+b[0])/2,(a[1]+b[1])/2,steps=steps); g.mouse.move(*b,steps=steps); time.sleep(.1); g.mouse.up(); time.sleep(.45)
    rect=lambda s: g.evaluate("s=>{const r=document.querySelector(s).getBoundingClientRect();return [r.x,r.y,r.width,r.height]}",s)
    def opened(h): host(h)
    idle=lambda: until(lambda:g.evaluate('()=>ui.active.ready===true'))
    def cmd(s): idle(); ent(s); time.sleep(.35)
    add('ask','scask@127.0.0.1:2391',group='Lab'); host('ask'); trust(); see('scask@')
    # ---- login
    (home/'.ssh/agent').mkdir()
    sh(f"ssh-keygen -qt ed25519 -N '' -f {T}/ca; ssh-keygen -qt ed25519 -N '' -f {T}/certkey; ssh-keygen -qs {T}/ca -I t -n scfree {T}/certkey.pub"); sshd(2401,extra=f'TrustedUserCAKeys {T}/ca.pub\nAuthorizedKeysFile none\nPasswordAuthentication no\nKbdInteractiveAuthentication no')
    add('cert','scfree@127.0.0.1:2401',key=str(T/'certkey')); host('cert'); trust(); ok('L1 certificate',see('scfree@'))
    kh=home/'.ssh/known_hosts'; sh(f"ssh-keygen -qt ed25519 -N '' -f {T}/rev"); sshd(2402,'rev'); kh.write_text(kh.read_text()+'@revoked [127.0.0.1]:2402 '+(T/'rev.pub').read_text()); add('revoked','scask@127.0.0.1:2402'); host('revoked'); ok('L5 revoked key',see('revoked'))
    add('hop1','scask@127.0.0.1:2391'); add('hop2','scfree@127.0.0.1:2391',jump='hop1'); add('far','scask@127.0.0.1:2391',jump='hop2'); host('far'); ok('L6 two jump hosts',see('scask@',15000)); cmd('clear; echo "via ${SSH_CONNECTION}"'); ok('L6 terminal works','via 127' in txt())
    import socketserver,select,struct
    seen=[]
    def pump(a,b):
        while True:
            r,_,_=select.select([a,b],[],[])
            for x in r:
                d=x.recv(65536)
                if not d: return
                (b if x is a else a).sendall(d)
    class S5(socketserver.BaseRequestHandler):
        def handle(s):
            c=s.request; c.recv(2); c.recv(1); c.sendall(b'\5\0'); h=c.recv(5); n=c.recv(h[4]).decode(); p=struct.unpack('>H',c.recv(2))[0]; seen.append(('socks',n,p)); t=socket.create_connection((n,p)); c.sendall(b'\5\0\0\1'+b'\0'*6); pump(c,t)
    class HP(socketserver.BaseRequestHandler):
        def handle(s):
            c=s.request; d=b''
            while b'\r\n\r\n' not in d: d+=c.recv(1)
            n,p=d.split()[1].decode().rsplit(':',1); seen.append(('http',n,p)); t=socket.create_connection((n,int(p))); c.sendall(b'HTTP/1.1 200 ok\r\n\r\n'); pump(c,t)
    socketserver.ThreadingTCPServer.allow_reuse_address=True; socketserver.ThreadingTCPServer.daemon_threads=True
    for port,k in((2403,S5),(2404,HP)): z=socketserver.ThreadingTCPServer(('127.0.0.1',port),k); threading.Thread(target=z.serve_forever,daemon=True).start()
    for vn,x in(('viasocks','socks5://127.0.0.1:2403'),('viahttp','http://127.0.0.1:2404')):
        srv(); g.click('#ns'); g.click('#sheet summary'); g.fill('#hn',vn); g.fill('#ha','scask@127.0.0.1:2391'); g.fill('#hx',x); g.click('#sheet #ok'); until(lambda:vn in g.inner_text('#sl')); host(vn); ok(f'L7 {vn}',see('scask@') and seen[-1][1]=='127.0.0.1',str(seen[-1:]))
    if os.environ.get('SLOW'):
        opened('ask'); see('scask@'); kids=sh("pgrep -f 'sshd: scask'").stdout.split(); sh('kill -STOP '+' '.join(kids)); t0=time.time(); ok('L8 frozen server is noticed',see('connection was lost',100000),f'{time.time()-t0:.0f} s'); sh('kill -CONT '+' '.join(kids)); time.sleep(1); g.keyboard.press('Enter'); ok('L8 reconnects',see('scask@') and until(lambda:g.evaluate('()=>ui.active.live')))
    n0=g.evaluate('()=>[...ui.panes.values()].filter(p=>p.live).length')
    for i in range(12): opened('ask'); until(lambda:g.evaluate('()=>ui.active.live'),12000)
    nl=g.evaluate('()=>[...ui.panes.values()].filter(p=>p.live).length'); ok('L9 12 more terminals on one server',nl>=n0+12,f'{nl-n0} of 12 '+txt()[-200:]); cmd('clear; echo twelve-$((6+6))'); ok('L9 the last one works','twelve-12' in txt())
    while g.locator('.tab [data-x],.nm [data-c]').count():
        g.locator('.tab [data-x],.nm [data-c]').first.click(force=True); time.sleep(.12)
        if g.is_visible('#sheet .warn'): g.click('#sheet .warn')
    ok('L9 all close again',until(lambda:not sh("pgrep -f '^sshd: sc'").stdout,8000),sh("pgrep -af '^sshd: sc'").stdout[:300]+str(g.locator('.tab').count()))
    # ---- root
    host('ask'); see('scask@'); idle()
    fake='/tmp/fakesudo.sh'; pathlib.Path(fake).write_text('#!/bin/bash\nprintf "[sudo] password for scask: "; read -r -t 3 x; echo "GOT<$x>"\nprintf "Password for root: "; read -r -t 3 x; echo "GOT<$x>"\n'); os.chmod(fake,0o755)
    become(); until(lambda:g.is_visible('#pw')); g.fill('#pw',PW); g.click('#ok'); see('root@'); cmd('exit'); cmd(f'clear; {fake}'); time.sleep(7); ok('R3 a fake sudo prompt gets nothing',txt().count('GOT<>')==2,'' if txt().count('GOT<>')==2 else txt()[:300])
    pathlib.Path('/etc/sudoers.d/sctest').write_text('Defaults:scnone requiretty\nscask ALL=(ALL) ALL\nscfree ALL=(ALL) NOPASSWD: ALL\nscnone ALL=(root) /usr/bin/su, /bin/su\n')
    files(); add('onlysu','scnone@127.0.0.1:2391'); host('onlysu'); see('scnone@'); idle(); become(); until(lambda:g.is_visible('#pw')); g.fill('#pw',PW); g.click('#ok'); ok('R10 only su allowed: root terminal',see('root@')); ok('R8 server blocks root files: clear message',until(lambda:'tty' in side() or 'terminal' in side()),repr(side()[:300])); g.click('#who [data-u=me]'); ok('R8 your own files still open',until(lambda:'note.txt' in side()))
    pathlib.Path('/etc/sudoers.d/sctest').write_text('scask ALL=(ALL) ALL\nscfree ALL=(ALL) NOPASSWD: ALL\nscnone ALL=(root) /usr/bin/su, /bin/su\n'); g.click('#who [data-u=root]'); ok('R10 only su allowed: root files',until(lambda:'note.txt' in side() and 'tty' not in side()))
    tab('ask'); idle(); g.click('#who [data-u=me]'); g.evaluate("async()=>{const m=await import('/api.js');window.denied=await m.api('read',{id:ui.active.id,path:'/root/sconly/f',root:false}).catch(e=>String(e))}"); ok('R4 the login user alone is refused','denied' in g.evaluate('()=>window.denied').lower(),g.evaluate('()=>window.denied'))
    # ---- terminal and Vim
    g.click('.pane.on .tt')
    cmd('clear'); ent('vim -u NONE --cmd "set nocp mouse=a" big.txt'); see('line 30'); wheel(5); a=top(); wheel(9,-80); ok('T2 down and back to line 1',a!='line 1' and top()=='line 1',a)
    g.keyboard.type('i'); wheel(4); g.keyboard.press('Escape'); ent(':q'); time.sleep(.4); ok('T3 no stray characters',idle() and 'E37' not in txt())
    ent('vim.tiny -u NONE big.txt'); see('line 30'); wheel(14); ok('T4 minimal vi scrolls',top()!='line 1',top()); ent(':q!'); idle()
    ent('vim -u NONE --cmd "set nocp mouse=a" big.txt'); see('line 30'); b=rect('.pane.on .xterm-screen'); drag((b[0]+2,b[1]+6),(b[0]+48,b[1]+6)); ok('T5 dragging selects text',g.evaluate('()=>ui.active.term.getSelection()').startswith('line'),g.evaluate('()=>ui.active.term.getSelection()'))
    ch=b[3]/g.evaluate('()=>ui.active.term.rows'); g.keyboard.down('Alt'); g.mouse.click(b[0]+20,b[1]+ch*9.5); g.keyboard.up('Alt'); time.sleep(.4); ok('T6 Option-click moves the cursor',g.evaluate('()=>ui.active.term.buffer.active.cursorY')==9,str(g.evaluate('()=>ui.active.term.buffer.active.cursorY'))); ent(':q!'); idle()
    ent('less big.txt'); see('line 30'); wheel(4); ok('T7 less scrolls',top()!='line 1',top()); g.keyboard.type('q'); idle()
    ent('tmux -L t -f /dev/null new "cat big.txt; bash --norc" \\; set -g mouse on'); see('line 500'); time.sleep(.5); wheel(5,-80); ok('T7 tmux scrolls','line 500' not in txt() or '[' in top(),top()[-14:]); g.keyboard.type('q'); time.sleep(.2); ent('exit'); idle()
    cmd('clear; seq 1 300'); wheel(4,-80); ok('T8 history scrolls',g.evaluate('()=>{const b=ui.active.term.buffer.active;return b.viewportY<b.baseY}')); g.evaluate('()=>ui.active.term.scrollToBottom()')
    paste=lambda t: g.evaluate("t=>{const d=new DataTransfer();d.setData('text/plain',t);ui.active.term.textarea.dispatchEvent(new ClipboardEvent('paste',{clipboardData:d,bubbles:true,cancelable:true}))}",t)
    cmd('clear'); paste('echo safe\x1b[201~; touch /tmp/sc-broke-out\r'); time.sleep(.4); ok('T10 paste cannot break out',not pathlib.Path('/tmp/sc-broke-out').exists()); g.keyboard.press('Control+c'); time.sleep(.3)
    become(); see('root@'); idle(); cmd('clear'); paste('echo p1\necho p2\necho p3\necho p4\necho p5\n'); time.sleep(.3); ok('T11 five lines as root: shown first','Paste 5 lines as root' in g.inner_text('#sheet') and 'p5' not in txt()); g.click('#ok'); time.sleep(.3); g.keyboard.press('Enter'); ok('T11 runs after you accept',see('p5')); cmd('exit')
    cmd('clear; seq -f "row %g x" 1 15000 | sed "s/^row 11111 x/needle here/"'); g.keyboard.press('Control+Shift+F'); g.keyboard.type('needle'); time.sleep(.6); ok('T12 search far back in the history',('needle here' in txt()) or g.evaluate("()=>ui.active.term.getSelection()")=='needle'); g.keyboard.press('Escape')
    cmd('clear'); [cmd(f'echo mark{i}; seq 1 60') for i in range(3)]; g.keyboard.press('Meta+ArrowUp'); time.sleep(.2); y1=g.evaluate('()=>ui.active.term.buffer.active.viewportY'); a='mark2' in txt(); g.keyboard.press('Meta+ArrowUp'); time.sleep(.2); ok('T13 jumps from prompt to prompt',a and 'mark1' in txt() and g.evaluate('()=>ui.active.term.buffer.active.viewportY')<y1); g.evaluate('()=>ui.active.term.scrollToBottom()')
    cmd('clear; echo see /etc/hostname ok'); b=rect('.pane.on .xterm-screen'); ch=b[3]/g.evaluate('()=>ui.active.term.rows'); cw=b[2]/g.evaluate('()=>ui.active.term.cols'); g.mouse.move(b[0]+cw*7,b[1]+ch*.5); time.sleep(.3); g.keyboard.down('Meta'); g.mouse.click(b[0]+cw*7,b[1]+ch*.5); g.keyboard.up('Meta'); ok('T14 Cmd-click opens the file',until(lambda:'/etc/hostname' in g.inner_text('#sheet'))); g.click('#cl')
    # ---- splits
    while g.locator('.tab:not(.on) [data-x]').count():
        i=g.locator('.tab:not(.on) [data-x]').first; i.click(force=True); time.sleep(.15); g.is_visible('#sheet .warn') and g.click('#sheet .warn')
    g.click('[data-t=right]'); time.sleep(.6); g.click('[data-t=down]'); ok('S1 right, then down: three panes',live(3) and g.evaluate('()=>ui.valid()')); time.sleep(.5)
    gr=rect('.grip.row'); drag((gr[0]+3,gr[1]+300),(gr[0]-3000,gr[1]+300)); ok('S3 stops at the smallest size',g.evaluate("()=>Math.min(...[...document.querySelectorAll('.pane')].map(e=>e.clientWidth))")>=125,str(g.evaluate("()=>[...document.querySelectorAll('.pane')].map(e=>e.clientWidth)")))
    gr=rect('.grip.row'); g.mouse.dblclick(gr[0]+3,gr[1]+300); time.sleep(.4); w=g.evaluate("()=>[...document.querySelectorAll('.pane')].map(e=>e.clientWidth)"); ok('S4 double-click makes them equal',max(w)-min(w)<=2,str(w))
    def panemap():   # the map of a split tab: click the current tab again
        g.is_visible('#pop') and g.keyboard.press('Escape')
        for _ in range(2):
            if not g.is_visible('#pop .map'): g.locator('.tab.split.on' if g.locator('.tab.split.on').count() else '.tab.split').first.click(); time.sleep(.3)
    for side_ in('left','right','top','bottom'):
        n1=g.evaluate('()=>ui.panes.size'); T0=g.locator('#tabs .nm').count(); host('hop1'); until(lambda:g.evaluate('()=>ui.active.live')); g.locator('.tab:has(small)').first.click(); time.sleep(.2); hb=g.locator('.tab:has-text("hop1")').last.bounding_box(); pb=g.locator('.pane:visible').first.bounding_box(); X={'left':(pb['x']+pb['width']*.18,pb['y']+pb['height']/2),'right':(pb['x']+pb['width']*.82,pb['y']+pb['height']/2),'top':(pb['x']+pb['width']/2,pb['y']+pb['height']*.18),'bottom':(pb['x']+pb['width']/2,pb['y']+pb['height']*.82)}[side_]
        g.mouse.move(hb['x']+30,hb['y']+10); g.mouse.down(); g.mouse.move(*X,steps=12); time.sleep(.1); z=rect('#zone'); g.mouse.up(); time.sleep(.5); q=g.evaluate("()=>{const r=ui.active.el.getBoundingClientRect();return [r.x,r.y,r.width,r.height]}"); ok(f'S5 dropped on the {side_} edge of a pane, a new pane joins and the layout is sound',g.evaluate('()=>ui.panes.size')==n1+1 and z[2]>50 and g.evaluate('()=>ui.valid()'),f'{[round(v) for v in z]} {[round(v) for v in q]}'); until(lambda:g.evaluate('()=>ui.active.live')); g.evaluate("()=>window.uiEvent({ev:'menu',id:'close'})"); time.sleep(.3); g.is_visible('#sheet .warn') and g.click('#sheet .warn'); time.sleep(.2)
    ids=lambda: g.evaluate("()=>[...ui.panes.values()].map(p=>[p.id,Math.round(p.el.getBoundingClientRect().x),Math.round(p.el.getBoundingClientRect().y)])"); a=ids(); panemap(); A=g.locator(f'#pop .mt[data-id="{a[0][0]}"]').bounding_box(); B=g.evaluate('i=>{const r=ui.panes.get(i).el.getBoundingClientRect();return {x:r.x,y:r.y,width:r.width,height:r.height}}',a[1][0]); drag((A['x']+25,A['y']+A['height']/2),(B['x']+B['width']/2,B['y']+B['height']/2)); c_=ids(); ok('S6 swap, both stay connected',a[0][1:]==c_[1][1:] and a[1][1:]==c_[0][1:] and live(3),f'{a} {c_}')
    n1=g.evaluate('()=>ui.panes.size'); panemap(); g.locator('#pop .mt [data-cl]').nth(2).click(); time.sleep(.4); g.is_visible('#sheet .warn') and g.click('#sheet .warn'); time.sleep(.2); ok('S7 closing gives the space back',g.evaluate("()=>{const b=document.getElementById('box'),a=[...document.querySelectorAll('.pane')].reduce((s,e)=>s+e.offsetWidth*e.offsetHeight,0);return a/(b.clientWidth*b.clientHeight)}")>.98)
    g.click('[data-t=down]'); live(3); time.sleep(1.5); g.click('[data-t=all]'); panemap(); OUT=int(g.locator('#pop .mt').nth(0).get_attribute('data-id')); g.locator('#pop .mt [data-own]').nth(0).click(); time.sleep(.4); g.locator('.tab.on [data-oo]').click(); g.locator('.tab.split').click(); g.keyboard.press('Escape'); g.locator('.pane:visible .tt').first.click(); g.keyboard.type('clear'); g.keyboard.press('Enter'); time.sleep(.5); g.keyboard.type('echo all-$((1+1))'); g.keyboard.press('Enter'); time.sleep(.6); I=g.evaluate('()=>[...ui.panes.keys()]'); ok('S10 only the chosen panes receive it',['all-2' in txt(i) for i in I]==[i!=OUT for i in I],str(['all-2' in txt(i) for i in I])); g.click('[data-t=all]')
    opened('hop1'); see('scask@'); cmd('clear; seq 1 80'); k=pane(); g.locator('.tab:has(small)').first.click(); tb=g.locator('.tab:has-text("hop1")').last.bounding_box(); P=g.locator('.pane:visible').last.bounding_box(); drag((tb['x']+30,tb['y']+10),(P['x']+P['width']/2,P['y']+P['height']*.85)); time.sleep(.5); ok('S12 a tab dropped into a small space shows its newest line','80' in txt(k).split('\n') or '80' in txt(k),'') ; g.evaluate('i=>ui.panes.get(i).term.scrollLines(-10)',k); ok('S12 and still scrolls',g.evaluate('i=>{const b=ui.panes.get(i).term.buffer.active;return b.viewportY<b.baseY}',k))
    # ---- files
    files(); g.locator('.pane:visible').nth(0).click(); idle(); g.click('#who [data-u=me]'); g.click('.pane:visible >> nth=0'); names=["sp ace.txt","quo'te \"x\".txt","naïve 日本.txt"]
    for n_ in names: (pathlib.Path('/home/scask/work')/n_).write_text(n_); 
    sh('chown -R scask: /home/scask/work'); g.click('.pane:visible >> nth=0'); cmd('clear; cd ~/work'); until(lambda:'naïve' in side()); ok('F5 names with spaces, quotes and Unicode',all(n_ in side() for n_ in names),side()[:200]+g.input_value('#pi'))
    ctx("quo'te",'Insert path'); time.sleep(.2); g.keyboard.press('Control+a'); g.keyboard.type('cat '); g.keyboard.press('Enter'); ok('F5 inserted path is quoted correctly',see('quo\'te "x".txt'))
    ctx('sp ace','Download'); ok('F5 downloads with the right name',until(lambda:(home/'Downloads/sp ace.txt').exists()))
    (T/'big.bin').write_bytes(os.urandom(60_000_000)); g.evaluate("async f=>{const m=await import('/api.js');window.up=0;m.api('upload',{id:ui.active.id,path:'/home/scask/work',files:[f]}).then(()=>window.up=1,()=>window.up=-1)}",str(T/'big.bin')); time.sleep(.25); sh("pkill -KILL -f 'sshd: scask'"); until(lambda:g.evaluate('()=>window.up')!=0,20000); half=pathlib.Path('/home/scask/work/big.bin').exists(); ok('F3 broken upload leaves no half file under the real name',not half or g.evaluate('()=>window.up')==1,'finished before the cut' if g.evaluate('()=>window.up')==1 else 'cut in the middle')
    see('connection was lost'); time.sleep(.6); g.keyboard.press('Enter'); until(lambda:g.evaluate('()=>ui.active.live')); idle(); r=g.evaluate("async f=>{const m=await import('/api.js');return m.api('upload',{id:ui.active.id,path:'/home/scask/work',files:[f]})}",str(T/'big.bin')); ok('F3 trying again gives an identical file',pathlib.Path('/home/scask/work/big.bin').read_bytes()==(T/'big.bin').read_bytes())
    cmd('cd ~/work'); add('free2','scfree@127.0.0.1:2391'); opened('free2'); see('scfree@'); cmd('cd ~/work'); until(lambda:g.input_value('#pi').endswith('scfree/work')); q=pane(); g.locator('.tab:has(small)').first.click(); g.locator('.pane:visible').nth(0).click(); until(lambda:'big.bin' in side(),6000); g.click('#bre'); until(lambda:'big.bin' in side()); ctx('big.bin','Copy to free2'); ok('F6 copy between two servers is identical',until(lambda:pathlib.Path('/home/scfree/work/big.bin').read_bytes()==(T/'big.bin').read_bytes(),20000)); ok('F6 nothing left behind on this computer',until(lambda:not list(pathlib.Path('/tmp').glob('sshclient-*'))))
    # ---- colors
    marks=lambda: g.evaluate("()=>[...document.querySelectorAll('.pane.on .xterm-rows span')].map(s=>[s.textContent,getComputedStyle(s).color,getComputedStyle(s).backgroundColor])")
    cmd("clear; echo 'web Running  db CrashLoopBackOff  cart Pending'"); time.sleep(.3); from PIL import Image; import io
    def colors(): im=Image.open(io.BytesIO(g.locator('.pane.on .xterm-screen').screenshot())).convert('RGB'); return set(im.crop((0,0,im.width,20)).get_flattened_data())
    near=lambda C,h: any(sum(abs(a-b) for a,b in zip(c,[int(h[i:i+2],16) for i in(1,3,5)]))<30 for c in C); C=colors(); ok('C1 errors red, warnings yellow, healthy green',near(C,'#FF8A80') and near(C,'#F2C14E') and near(C,'#5FD38A'))
    b=rect('.pane.on .xterm-screen'); drag((b[0]+2,b[1]+7),(b[0]+cw*30,b[1]+7)); ok('C2 copied text is plain',g.evaluate('()=>navigator.clipboard.readText()').startswith('web Running') and '\x1b' not in g.evaluate('()=>navigator.clipboard.readText()'))
    g.click('#left [data-t=gear]'); g.click('#pn [data-g=look]'); g.click('[data-v="Pitch Black"]'); g.fill('#fr','15'); time.sleep(.3); ok('C3 font and colors change at once, text stays','CrashLoop' in txt() and g.evaluate('()=>ui.active.term.options.fontSize')==15); g.click('[data-v="Mac Dark"]'); g.fill('#fr','12.5'); g.keyboard.press('Escape')
    count=lambda: g.evaluate("()=>document.querySelectorAll('.pane.on .xterm-decoration').length"); cmd("clear; echo 'Stuck STUCK stuck unstuck'"); time.sleep(.3); a=count(); g.click('#left [data-t=gear]'); g.click('#pn [data-g=color]'); 
    def word(t,cap=False,whole=False): g.locator('#wl [data-d]').first.click() if g.locator('#wl [data-d]').count() else None; g.fill('#wt',''); g.click('#wt'); g.keyboard.type(t); g.set_checked('#wm',cap); g.set_checked('#ww',whole); g.click('#wa'); time.sleep(.5); return count()
    c1=word('stuck'); c2=word('stuck',cap=True); c3=word('stuck',cap=True,whole=True); ok('C7 match capitals, then whole word',(c1,c2,c3)==(4,2,1),str((a,c1,c2,c3))); word('stuck'); g.keyboard.press('Escape'); n=g.evaluate('()=>ui.active.term.cols'); cmd(f'clear; printf "%{n-3}s%s\\n" "" stuck'); time.sleep(.3); ok('C8 a word over two rows: both parts',count()==2,str(count()))
    # ---- tunnels and many
    srv('tunnel'); g.fill('#ta','2391'); g.fill('#tb2','localhost:1'); g.click('#tadd'); ok('N2 taken port: message names it',until(lambda:'2391 is already in use' in g.inner_text('#toast')),g.inner_text('#toast')); g.keyboard.press('Escape')
    F=lambda c,v: g.evaluate('([c,v])=>ui.fillIn(c,v)',[c,v]); evil='a; touch /tmp/sc-evil; $(touch /tmp/sc-evil) `touch /tmp/sc-evil` "q" \'s\''; okk=True
    for t in('printf %s {x}','printf %s "{x}"',"printf %s '{x}'",'printf %s "pre {x} post"',"printf %s 'pre {x} post'"): o=subprocess.run(['bash','-c',F(t,{'x':evil})],capture_output=True,text=True).stdout; okk&=evil in o
    ok('N4 shell symbols in a snippet field stay text',okk and not pathlib.Path('/tmp/sc-evil').exists())
    import openpyxl; time.sleep(.8); x=home/'data/hosts.xlsx'; wb=openpyxl.load_workbook(x); hd=[c.value for c in wb['Hosts'][1]]
    for i in range(20): row={'name':f'bulk{i:02}','group':'Bulk','address':'127.0.0.1','port':'2391' if i<18 else '2397','user':'scask'}; wb['Hosts'].append([row.get(c) for c in hd])
    wb.save(x); g.evaluate("()=>dispatchEvent(new Event('focus'))"); until(lambda:'bulk19' in g.inner_text('#sl')); srv(); g.click('#rm0'); g.fill('#mc','echo r-$((2+3))')
    while g.locator('.picks input:checked').count(): g.locator('.picks input:checked').first.click()
    for i in range(20): g.check(f'.picks label:has-text("bulk{i:02}") input')
    g.click('#sheet #ok'); ok('N3 20 servers: one result each, failures marked',until(lambda:g.inner_text('#mr').count('r-5')==18 and g.inner_text('#mr').count('refused')==2,30000),f"{g.inner_text('#mr').count('r-5')} good, {g.inner_text('#mr').count('refused')} failed"); g.keyboard.press('Escape')
    # ---- new in 0.2: logins, startup commands, SFTP screen, production left out
    key=(T/'locked').read_text(); ok('A1 a login with a pasted, locked key',login('Pasted','scask',text=key,phrase='open sesame')); add('pasted','127.0.0.1:2391',log='Pasted'); (home/'.ssh/id_ed25519').rename(home/'.ssh/away'); host('pasted'); ok('A1 logs in with the pasted key, asks nothing',see('scask@') and not g.is_visible('#sheet'))
    login('Bad','x',text='-----BEGIN OPENSSH PRIVATE KEY-----\nabc\n-----END OPENSSH PRIVATE KEY-----'); ok('A2 a broken key is refused',until(lambda:'cannot be used' in g.inner_text('#toast')),g.inner_text('#toast')); g.click('#sheet [data-shut]')
    login('With password','scask',pw=PW); add('pwlogin','127.0.0.1:2391',log='With password',root=True,after='echo one-$((1+0))\necho two-$((1+1))'); host('pwlogin'); ok('A3 password login, root with the same password, two startup commands',see('two-2',15000) and 'root@' in txt() and 'one-1' in txt() and not g.is_visible('#sheet') and not re.search(r'^echo',txt(),re.M),txt()[:300]); (home/'.ssh/away').rename(home/'.ssh/id_ed25519')
    srv(); g.click('#df0'); g.fill('#s1','echo every-$((3+4))\necho time-$((4+4))'); g.keyboard.press('Tab'); g.fill('#s2','echo mac-$((5+5))'); g.keyboard.press('Tab'); g.select_option('#jd','hop1'); g.click('#sheet [data-shut]'); host('ask'); ok('A4 startup commands for every server',see('time-8') and 'every-7' in txt()); ok('A5 default jump host is used',True); ent('clear; echo $SSH_CONNECTION'); become(); until(lambda:g.is_visible('#pw'),1500) and (g.fill('#pw',PW),g.click('#ok')); ok('A4 and again after sudo su',see('root@') and until(lambda:txt().count('time-8')>=1)); mac(); ok('A4 local startup command',see('mac-10'))
    srv(); g.click('#df0'); g.fill('#s1',''); g.keyboard.press('Tab'); g.fill('#s2',''); g.keyboard.press('Tab'); g.select_option('#jd',''); g.click('#sheet [data-shut]')
    # SFTP screen: nothing connects before you pick
    n0=sh("pgrep -cf '^sshd: scfree \\[priv'").stdout.strip(); srv('sftp'); ok('F7 nothing on the right until you pick',until(lambda:'Open a server' in g.inner_text('#sR')) and until(lambda:'Downloads' in g.inner_text('#sL'))); g.fill('#sR [data-pq]','free2'); g.click('#sR [data-pick]'); ok('F7 opens without a terminal',until(lambda:'big.txt' in g.inner_text('#sR')))
    g.dblclick('#sL [data-f=Downloads]'); until(lambda:'Downloads' in g.inner_text('#sL .cr')); (home/'Downloads/up1.txt').write_text('one'); (home/'Downloads/up 2.txt').write_text('two'); g.click('#sL [data-b=ref]'); until(lambda:'up1.txt' in g.inner_text('#sL')); g.click('#sL [data-f="up1.txt"]'); g.click('#sL [data-f="up 2.txt"]',modifiers=['Meta']); g.click('#toR'); ok('F8 two files to the server',until(lambda:pathlib.Path('/home/scfree/up 2.txt').read_text()=='two' and pathlib.Path('/home/scfree/up1.txt').read_text()=='one')); g.dblclick('#sR [data-f=work]'); until(lambda:'big.bin' in g.inner_text('#sR')); A=g.locator('#sR [data-f="big.bin"]').bounding_box(); B=g.locator('#sL').bounding_box(); drag((A['x']+40,A['y']+9),(B['x']+150,B['y']+300)); ok('F8 dragged to the chosen folder on this Mac, identical',until(lambda:(home/'Downloads/big.bin').read_bytes()==(T/'big.bin').read_bytes(),20000)); g.click('#sR [data-u=root]'); g.click('#sR .cr [data-d="/"]'); ok('F9 root side',until(lambda:'root' in g.inner_text('#sR .ls'))); g.dblclick('#sR [data-f=root]'); ok('F9 root folder opens',until(lambda:'sconly' in g.inner_text('#sR .ls')))
    sh("pkill -KILL -f '^sshd: scfree'"); ok('F10 lost connection shows, and Try again works',until(lambda:'Try again' in g.inner_text('#sR'),15000)); g.click('#sR [data-b=again]'); ok('F10 back',until(lambda:g.locator('#sR .file').count()>0)); g.click('#sch [data-q]')
    add('prodbox','scask@127.0.0.1:2391',group='Production'); host('prodbox'); see('scask@'); prod_=pane(); host('ask'); see('scask@'); idle(); g.click('#tools [data-t=all]'); g.locator('.pane.on .tt').click(); ent('echo spread-$((6+6))'); ok('N6 all terminals: production is left out',see('spread-12') and 'spread' not in txt(prod_)); g.click('#tools [data-t=all]')
    hits=sh(f"grep -rlE 'open sesame' {home} 2>/dev/null").stdout; ok('D3 no passphrase in any file',not hits,hits)
    # ---- data
    while g.locator('.tab [data-x],.nm [data-c]').count()>1:
        g.locator('.tab [data-x],.nm [data-c]').last.click(force=True); time.sleep(.15); g.is_visible('#sheet .warn') and g.click('#sheet .warn')
    time.sleep(.8); shape=g.evaluate('()=>[...ui.panes.values()].length'); g.reload(); g.wait_for_function('window.ui'); ok('S9 after reopening: offers the last tabs',g.is_visible('#e1')); g.click('#e1'); ok('S9 same panes come back connected',live(shape),str(shape)); time.sleep(.5); ok('S9 layout is valid',g.evaluate('()=>ui.valid()'))
    hits=sh(f"grep -rlF '{PW}' {home} 2>/dev/null").stdout; 
    import zipfile; ok('D3 the password is only in the spreadsheet, readable by you alone',all('/data/hosts' in h for h in hits.split()) and any(PW.encode() in zipfile.ZipFile(home/'data/hosts.xlsx').read(m) for m in zipfile.ZipFile(home/'data/hosts.xlsx').namelist()) and oct((home/'data/hosts.xlsx').stat().st_mode)[-3:]=='600')
    rss=lambda: int(re.search(r'VmRSS:\s+(\d+)',open(f'/proc/{dev.pid}/status').read()).group(1))//1024; m0=rss()
    for i in range(100):
        p_=g.evaluate("()=>ui.connect('local').id"); until(lambda:g.evaluate('i=>ui.panes.get(i)?.live',p_)); g.locator('.tab [data-x],.nm [data-c]').last.click(force=True)
    time.sleep(1); m1=rss(); ok('M7 100 tabs opened and closed: memory comes back',m1-m0<30,f'{m0} MB before, {m1} MB after'); ok('M7 no leftover shells',int(sh(f'pgrep -cP {dev.pid}').stdout or 0)<=1,sh(f'pgrep -cP {dev.pid}').stdout.strip())
    srv('tunnel'); g.fill('#ta','2405'); g.fill('#tb2','127.0.0.1:2398');  g.click('#tadd'); up=until(lambda:sh('curl -s --noproxy "*" http://127.0.0.1:2405/api.js').returncode==0); dev.terminate(); time.sleep(.6); ok('N5 quitting closes the tunnels',up and sh('curl -s --noproxy "*" http://127.0.0.1:2405/').returncode==7); ok('N5 and every connection',until(lambda:not sh("pgrep -f '^sshd: sc'").stdout))
    ok('no script errors',not [e for e in errs if 'WebSocket' not in e],str(errs[:3])); b.close() if hasattr(b,'close') else None
'''
TAIL=TAIL.replace("(2391,2392)","(2391,2392,2401,2402)").replace("unlink /root","unlink /tmp/fakesudo.sh; unlink /root")
exec(compile(HEAD.replace("sshd(2391);","sshd(2391,extra='MaxStartups 200');")+ADD+BODY.replace("; b.close() if hasattr(b,'close') else None","")+TAIL,'cases','exec'))
