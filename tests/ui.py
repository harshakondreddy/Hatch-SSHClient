# The real interface in a browser, on the real core, against real SSH servers on this machine. Needs Linux and root.
import json,os,pathlib,re,shutil,subprocess,sys,tempfile,time,socket,threading,http.server,functools
from playwright.sync_api import sync_playwright
H=pathlib.Path(__file__ if '__file__' in globals() else '/home/claude/sshclient/tests/x').parent.parent; DEV=os.environ.get('DEVSERVER','/home/claude/sctarget/debug/devserver'); T=pathlib.Path(tempfile.mkdtemp(prefix='sc.')); os.chmod(T,0o755); fails=CNT=0
def ok(name,c,x=''):
    global fails,CNT; CNT+=1; fails+=not c; print(('ok   ' if c else 'FAIL ')+name,x,flush=True)
sh=lambda c: subprocess.run(c,shell=True,capture_output=True,text=True)
PW='correct-horse-7'; US=['scask','scfree','scnone']
for u in US: sh(f"useradd -m -s /bin/bash {u}; echo {u}:{PW}|chpasswd; mkdir -p /home/{u}/.ssh; seq -f 'line %g' 1 500 > /home/{u}/big.txt; echo hello > /home/{u}/note.txt; mkdir /home/{u}/work")
sh(f"for k in host host2 user; do ssh-keygen -qt ed25519 -N '' -f {T}/$k; done; ssh-keygen -qt rsa -b 2048 -N 'open sesame' -f {T}/locked; mkdir -p /root/sconly; echo secret-root > /root/sconly/f; chmod 600 /root/sconly/f")
for u in US: sh(f"cat {T}/user.pub {T}/locked.pub > /home/{u}/.ssh/authorized_keys; chown -R {u}: /home/{u}")
pathlib.Path('/etc/sudoers.d/sctest').write_text('scask ALL=(ALL) ALL\nscfree ALL=(ALL) NOPASSWD: ALL\n'); os.chmod('/etc/sudoers.d/sctest',0o440)
def sshd(p,host='host',extra=''): (T/f'c{p}').write_text(f'Port {p}\nListenAddress 127.0.0.1\nHostKey {T}/{host}\nPidFile {T}/p{p}\nUsePAM yes\nStrictModes no\nSubsystem sftp internal-sftp\n{extra}\n'); r=sh(f'mkdir -p /run/sshd; /usr/sbin/sshd -f {T}/c{p}'); r.returncode and print(r.stderr)
def stop(p): sh(f'kill $(cat {T}/p{p})'); time.sleep(.3)
sshd(2391); sshd(2392,extra='PasswordAuthentication no\nKbdInteractiveAuthentication yes\nPubkeyAuthentication no')
home=T/'home'; (home/'.ssh').mkdir(parents=True); (home/'Downloads').mkdir(); shutil.copy(T/'user',home/'.ssh/id_ed25519'); os.chmod(home/'.ssh/id_ed25519',0o600)
(home/'.ssh/config').write_text('Host lab-a lab-b\n  HostName 10.9.8.7\n  User ops\n  Port 2200\nHost *\n  ServerAliveInterval 5\n')
E=dict(os.environ,HOME=str(home),PORT='2399',USER='tester',SHELL='/bin/bash'); E.pop('SSH_AUTH_SOCK',None)
dev=subprocess.Popen([DEV],env=E,stdout=subprocess.PIPE,stderr=open(T/'err','w'))
dev.stdout.readline()
class Q(http.server.SimpleHTTPRequestHandler):
    def log_message(s,*a): pass
web=http.server.ThreadingHTTPServer(('127.0.0.1',2398),functools.partial(Q,directory=str(H/'ui'))); threading.Thread(target=web.serve_forever,daemon=True).start()
shots=pathlib.Path(os.environ.get('SHOTS',T)); shots.mkdir(exist_ok=True)
try:
  with sync_playwright() as p:
    b=p.chromium.launch(channel='chromium'); c=b.new_context(viewport=dict(width=1180,height=740),permissions=['clipboard-read','clipboard-write'],color_scheme='dark'); g=c.new_page(); errs=[]; g.on('pageerror',lambda e:(errs.append(str(e)),print('   pageerror',e))); g.on('console',lambda m:(errs.append(m.text),print('   console',m.text[:300])) if m.type=='error' else None)
    wire=[]  # file reads asked of the core and their answers, printed when the editor does not open
    def watch(ws):
        ask={}
        def sent(f):
            if isinstance(f,str) and '"cmd":"read"' in f: m=json.loads(f); ask[m.get('n')]=time.time(); wire.append(('asked',m['a'].get('path'),m['a'].get('root')))
        def got(f):
            if isinstance(f,str) and f.startswith('{'):
                m=json.loads(f)
                if m.get('re') in ask: wire.append(('answered after %.1fs'%(time.time()-ask.pop(m['re'])),str(m.get('error') or 'ok')[:200]))
        ws.on('framesent',sent); ws.on('framereceived',got)
    g.on('websocket',watch)
    g.goto('http://127.0.0.1:2398/?port=2399'); g.wait_for_function('window.ui'); g.add_style_tag(content='body{background:linear-gradient(170deg,#183F5E,#2C8C86 52%,#7A3E57)!important}')
    txt=lambda i=None: g.evaluate('i=>ui.text(i??undefined)',i)
    def see(t,ms=9000,i=None):
        e=time.time()+ms/1000
        while time.time()<e:
            if t in txt(i): return True
            time.sleep(.06)
        print('   screen:',re.sub(r'\s*\n\s*','|',txt(i))[-600:]); return False
    ent=lambda s:(g.keyboard.type(s),g.keyboard.press('Enter')); side=lambda: g.inner_text('#files')
    def until(f,ms=8000):
        e=time.time()+ms/1000
        while time.time()<e:
            try:
                if f(): return True
            except Exception as x: last=x
            time.sleep(.06)
        return False
    def srv(k='servers'):
        if g.is_visible('#page'): g.click('#pd')
        if not g.is_visible('#lib'): g.click('#srv'); g.mouse.move(600,700)
        g.click(f'#lb [data-l={k}]')
    def srow(n): return g.locator('.srv').filter(has=g.locator(f'b:text-is("{n}")')).first
    def host(n): srv(); srow(n).dblclick()
    def mac(): host('This Mac')   # This Mac is a row in Servers, not a top bar button
    def tab(n):
        g.locator('.tab,.nm').filter(has_text=n).first.click()
        g.is_visible('#pop') and g.keyboard.press('Escape')   # the current split tab opens a map of its panes
    def files(on=True):
        if g.is_visible('#fp')!=on: g.click('#tools [data-t=dir]')
    def become(): g.locator('.pane.on .tt').click(); until(lambda:g.evaluate('()=>ui.active.ready===true')); g.keyboard.type('sudo su'); g.keyboard.press('Enter')
    def login(name,user,pw='',file='',text='',phrase=''):
        srv('logins'); g.click('#nl'); g.fill('#ln',name); g.fill('#lu',user); g.fill('#lp',pw)
        if file: g.click('#lk0 [data-v=file]'); g.fill('#lf',file)
        if text: g.click('#lk0 [data-v=text]'); g.fill('#lt',text); phrase and g.fill('#lh',phrase)
        g.click('#sheet #ok'); return until(lambda:name in g.inner_text('#lb'))
    ok('empty list offers to add or import',g.is_visible('#h1') and g.is_visible('#im0')); g.click('#im0'); ok('~/.ssh/config is read with the real ssh program',until(lambda:'lab-a' in g.inner_text('#sheet')) and 'ops@10.9.8.7:2200' in g.inner_text('#sheet')); g.click('#ok'); ok('imported servers are in the list',until(lambda:'lab-b' in g.inner_text('#sl')))
    def add(name,addr,user='',group='Lab',root=False,jump='',key='',after='',log=''):
        key and login(name+' key',user or addr.split('@')[0],file=key); srv(); g.click('#ns'); g.fill('#hn',name); g.fill('#ha',addr); g.fill('#hg',group); (key or log) and g.select_option('#hl',label=re.compile(re.escape(log or name+' key'))) if False else None
        if key or log: g.click('#has [data-v=saved]'); g.eval_on_selector('#hl',"(e,n)=>{e.value=[...e.options].find(o=>o.textContent.startsWith(n+' (')).value;e.dispatchEvent(new Event('change'))}",log or name+' key')
        elif user: g.fill('#hu',user)
        if jump: g.click('#jo'); g.click('#js [data-v=list]'); g.select_option('#hj',label=jump)
        g.fill('#hc',after); root and g.click('#hr'); g.click('#sheet #ok'); until(lambda:name in g.inner_text('#sl'))
    add('k8s-master-1','scask@127.0.0.1:2391'); host('k8s-master-1')
    fp=sh(f'ssh-keygen -lf {T}/host.pub').stdout.split()[1]; ok('first connection shows the real fingerprint',until(lambda:fp in g.inner_text('#sheet'))); g.screenshot(path=str(shots/'1-trust.png')); g.click('#ok')
    ok('logs in with your usual key',see('scask@')); ok('server saved in known_hosts',until(lambda:'[127.0.0.1]:2391 ssh-ed25519' in (home/'.ssh/known_hosts').read_text())); files(); ok('file side bar shows the server',until(lambda:'note.txt' in side())); 
    ent('cd work'); ok('no welcome text, starts at the prompt',txt().lstrip().startswith('scask@'),txt()[:200]) ; g.click('.pane.on .tt'); ent('cd work') if False else None; ok('files follow the terminal',until(lambda:g.input_value('#pi').endswith('/work'))); ent('cd'); ent('clear; echo hi-$((40+2)); stty size'); ok('terminal works',see('hi-42')); until(lambda:'note.txt' in side())
    sz=g.evaluate('()=>[ui.active.term.rows,ui.active.term.cols].join(" ")'); ok('size reaches the server',see(sz),sz); ok('figures in the bottom bar',until(lambda:'CPU' in g.inner_text('#st') and 'Mem' in g.inner_text('#st')),g.inner_text('#st').replace('\n',' '))
    # root
    ent('clear'); time.sleep(.4); g.keyboard.type('sudo su'); g.keyboard.press('Enter'); ok('typing sudo su asks for the password in a window',until(lambda:'Become root on' in g.inner_text('#sheet'))); g.fill('#pw','wrong'); g.click('#ok'); ok('wrong password asks again',until(lambda:'Not accepted' in g.inner_text('#sheet'),12000)); g.fill('#pw',PW); g.check('#sv'); g.screenshot(path=str(shots/'2-root.png')); g.click('#ok')
    ok('root terminal',see('root@')); ok('shows sudo su, not the helper name','become_root' not in txt() and '$ sudo su' in txt() and '777' not in txt(),txt()[-300:] if 'become_root' in txt() else ''); ent('clear; id -u; cd /root/sconly; cat f'); ok('works as root',see('secret-root')); ok('a root tab keeps a plain name',until(lambda:g.evaluate('()=>String(ui.active.uid)==="0"')) and g.locator('#tabs .rt').count()==0); ok('files switch to root and follow',until(lambda:g.input_value('#pi').endswith('/root/sconly') and '\nf' in '\n'+side())); ok('password never on screen',PW not in txt())
    until(lambda:g.locator('#fp .file').count()==1); time.sleep(1); g.evaluate('''()=>{const t0=performance.now(),L=window.seen=[],at=()=>Math.round(performance.now()-t0);
      for(const n of ['pointerdown','pointerup','click','dblclick'])document.addEventListener(n,e=>L.push([at(),n,e.detail,(e.target.closest('[data-f]')?.dataset.f)??e.target.id??e.target.tagName]),true);
      new MutationObserver(()=>L.push([at(),'list redrawn'])).observe(document.getElementById('files'),{childList:true})}'''); g.dblclick('.file:has-text("f")'); opened=until(lambda:g.input_value('#tx',timeout=500)=='secret-root\n'); ok('root file opens in the editor',opened,'' if opened else {'events':g.evaluate('()=>window.seen.slice(-14)'),'reads':wire[-4:],'path':g.input_value('#pi'),'files':g.locator('#files .file').all_inner_texts()[:12],'sheet':g.inner_text('#sheet')[:300] if g.is_visible('#sheet') else None,'toast':g.inner_text('#toast') if g.is_visible('#toast') else None,'at':g.evaluate("()=>{const f=[...document.querySelectorAll('.file')].find(x=>x.textContent.includes('f')); if(!f) return 'no .file with f'; const r=f.getBoundingClientRect(); const e=document.elementFromPoint(r.x+r.width/2,r.y+r.height/2); return [f.outerHTML.slice(0,200), r.x, r.y, r.width, e&&e.outerHTML.slice(0,200)]}")}); g.fill('#tx','changed by app\n'); g.screenshot(path=str(shots/'3-editor.png')); g.click('#ok'); ok('saved as root, owner and mode kept',until(lambda:pathlib.Path('/root/sconly/f').read_text()=='changed by app\n') and sh('stat -c "%U %a" /root/sconly/f').stdout.strip()=='root 600')
    g.dblclick('.file:has-text("f")'); until(lambda:g.is_visible('#tx')); time.sleep(1.1); pathlib.Path('/root/sconly/f').write_text('someone else\n'); g.fill('#tx','mine\n'); g.click('#ok'); ok('a file changed meanwhile is not overwritten',until(lambda:'Someone changed' in g.inner_text('#mm')) and pathlib.Path('/root/sconly/f').read_text()=='someone else\n'); g.click('#cl'); g.click('#cl')
    ent('exit'); ok('exit goes back to your user, files too',until(lambda:g.evaluate('()=>String(ui.active.uid)!=="0"')) and until(lambda:'note.txt' in side()))
    ent('clear; touch made-by-shell'); ok('file list shows a file made in the terminal',until(lambda:'made-by-shell' in side(),4000)); ent('unlink made-by-shell'); ok('and when it is gone',until(lambda:'made-by-shell' not in side(),4000))
    # split on the same connection, saved sudo password
    g.click('[data-t=right]'); ok('split right opens a second terminal without a new login',until(lambda:g.evaluate('()=>[...ui.panes.values()].filter(p=>p.live).length==2')) and int(sh("pgrep -cf 'sshd.*scask@'").stdout or 0)>=1); see('scask@'); become(); ok('Become root uses the saved password without asking',see('root@') and not g.is_visible('#sheet'))
    ent('clear; echo pod is STUCK, error on 10.42.3.8; whoami'); see('root'); time.sleep(.3); ok('own word and built-in colors',g.evaluate("()=>document.querySelectorAll('.pane.on .xterm-decoration').length")>=3)
    r=g.evaluate("()=>{const r=document.querySelector('.grip').getBoundingClientRect();return [r.x+3,r.y+200]}"); w0=g.evaluate('()=>ui.active.term.cols'); g.mouse.move(*r); g.mouse.down(); g.mouse.move(r[0]-150,r[1],steps=6); g.mouse.up(); time.sleep(.4); ok('dragging the bar resizes',g.evaluate('()=>ui.active.term.cols')>w0+10)
    g.screenshot(path=str(shots/'4-main.png'))
    # Vim
    ent('clear; vim -u NONE --cmd "set nocp mouse=a" /home/scask/big.txt'); see('line 1'); bx=g.evaluate("()=>{const r=document.querySelector('.pane.on .tt').getBoundingClientRect();return [r.x+80,r.y+120]}"); g.mouse.move(*bx); [(g.mouse.wheel(0,80),time.sleep(.03)) for _ in range(6)]; time.sleep(.4); ok('scrolling inside Vim',txt().split('\n')[0].strip()!='line 1',txt().split('\n')[0]); ent(':q!')
    time.sleep(.4); ent('clear'); time.sleep(.4); ent('vim -u NONE --cmd "set nocp mouse= showmode ruler" /home/scask/big.txt'); see('line 30'); g.mouse.move(*bx); [(g.mouse.wheel(0,80),time.sleep(.03)) for _ in range(3)]; time.sleep(.4); ok('Vim without mouse support: the page moves at once',txt().split('\n')[0].strip()!='line 1',txt().split('\n')[0]); g.keyboard.type('i'); time.sleep(.2); [(g.mouse.wheel(0,80),time.sleep(.03)) for _ in range(2)]; time.sleep(.2); g.keyboard.press('Escape'); time.sleep(.2); ent(':q'); time.sleep(.4); ok('scrolling while typing in Vim changes nothing','No write' not in txt() and 'E37' not in txt()); 
    t0=time.time(); ent('clear; head -c 20000000 /dev/zero | tr "\\0" x | fold -w 100; echo; echo END-$((1+1))'); ok('20 MB of output',see('END-2',60000),f'{time.time()-t0:.1f} s')
    ent('clear'); g.keyboard.press('Control+Shift+F'); g.keyboard.press('Escape')
    # files as the user
    tab('k8s-master-1'); g.click('.pane:visible >> nth=0'); files(); until(lambda:'note.txt' in side()); g.click('#newf'); g.fill('#nm','new file.txt'); g.click('#ok'); ok('new file opens in the editor',until(lambda:g.is_visible('#tx'))); g.fill('#tx','abc'); g.click('#ok'); ok('new file saved',until(lambda:pathlib.Path('/home/scask/new file.txt').read_text()=='abc'))
    def ctx(name,item): g.click(f'.file:has-text("{name}")',button='right'); g.click(f'#menu button:has-text("{item}")')
    until(lambda:'new file.txt' in side()); ctx('new file.txt','Rename'); g.fill('#nm','ren.txt'); g.click('#ok'); ok('rename',until(lambda:'ren.txt' in side())); ctx('ren.txt','Permissions'); g.fill('#nm','600'); g.click('#ok'); ok('permissions',until(lambda:sh('stat -c %a /home/scask/ren.txt').stdout.strip()=='600')); ctx('ren.txt','Download'); ok('download',until(lambda:(home/'Downloads/ren.txt').read_text()=='abc')); ctx('ren.txt','Delete'); g.click('#ok'); ok('delete',until(lambda:not pathlib.Path('/home/scask/ren.txt').exists()))
    (T/'up').mkdir(); (T/'up/a').mkdir(); (T/'up/a/x.bin').write_bytes(os.urandom(3_000_000)); r=g.evaluate("async f=>{const m=await import('/api.js');return m.api('upload',{id:ui.active.id,path:'/home/scask',files:[f]})}",str(T/'up/a')); ok('folder upload matches',r==1 and pathlib.Path('/home/scask/a/x.bin').read_bytes()==(T/'up/a/x.bin').read_bytes())
    # other logins
    add('free','127.0.0.1:2391','scfree',root=True); host('free'); ok('becomes root by itself where no password is needed',see('root@') and not g.is_visible('#sheet'))
    add('norights','127.0.0.1:2391','scnone',root=True); host('norights'); until(lambda:g.is_visible('#pw')); g.fill('#pw',PW); g.click('#ok'); ok('no sudo rights: the server message shows and you stay logged in',see('not in the sudoers') or see('not allowed'))
    add('otp','127.0.0.1:2392','scask'); host('otp'); until(lambda:g.is_visible('#ok') and '2392' in g.inner_text('#sheet')); g.click('#ok'); ok('keyboard-interactive login asks',until(lambda:g.is_visible('#pw'))); g.fill('#pw',PW); g.click('#ok'); ok('keyboard-interactive login works',see('scask@'))
    add('viajump','127.0.0.1:2391','scfree',jump='k8s-master-1'); host('viajump'); ok('jump host',see('scfree@')); ent('clear; echo $SSH_CONNECTION | wc -w'); ok('jump host terminal works',see('4'))
    add('lockedkey','127.0.0.1:2391','scask',key=str(T/'locked')); host('lockedkey'); ok('locked key asks for its passphrase',until(lambda:'Unlock your key' in g.inner_text('#sheet'))); g.fill('#pw','open sesame'); g.click('#ok'); ok('locked RSA key logs in',see('scask@'))
    add('nowhere','no-such-host.invalid'); host('nowhere'); ok('unknown name: clear message',see('Cannot find a server')); add('closed','127.0.0.1:2397'); host('closed'); ok('closed port: clear message',see('refused the connection'))
    # tunnels
    back=http.server.ThreadingHTTPServer(('127.0.0.1',2395),functools.partial(Q,directory=str(T/'up'))); threading.Thread(target=back.serve_forever,daemon=True).start()
    srv('tunnel'); 
    def tun(kind,port,to=''): g.select_option('#tk',kind); g.select_option('#th',label='k8s-master-1'); g.fill('#ta',port); to and g.fill('#tb2',to); g.click('#tadd'); until(lambda:'up' in g.inner_text('#toast')); time.sleep(.3)
    tun('Local','2394','127.0.0.1:2395'); ok('local tunnel',until(lambda:'x.bin' in sh('curl -s --noproxy "*" http://127.0.0.1:2394/a/').stdout)); tun('SOCKS','2393'); ok('SOCKS tunnel',until(lambda:'x.bin' in sh('curl -s --noproxy "" --socks5-hostname 127.0.0.1:2393 http://127.0.0.1:2395/a/').stdout)); tun('Remote','2390','127.0.0.1:2395'); ok('remote tunnel',until(lambda:'x.bin' in sh('curl -s --noproxy "*" http://127.0.0.1:2390/a/').stdout)); g.screenshot(path=str(shots/'5-tunnels.png'))
    g.click('#lb input[data-i="0"]'); ok('tunnel off closes the port',until(lambda:sh('curl -s --noproxy "*" http://127.0.0.1:2394/').returncode==7)); g.keyboard.press('Escape')
    # many
    srv(); g.click('#rm0'); g.fill('#mc','id -un; hostname'); 
    while g.locator('.picks input:checked').count(): g.locator('.picks input:checked').first.click()
    for x in ('k8s-master-1','free'): g.check(f'.picks label:has-text("{x}") input')
    g.check('#mr0'); g.click('#sheet #ok'); did=until(lambda:g.inner_text('#mr').count('root')==2,20000); ok('run on many servers as root',did,'' if did else repr(g.inner_text('#mr')[:900])); g.screenshot(path=str(shots/'6-many.png')); g.keyboard.press('Escape')
    # local terminal
    mac(); until(lambda:g.evaluate('()=>ui.active.live')); ent('cd /etc; echo local-$((1+1))'); ok('local terminal',see('local-2')); ok('local files follow',until(lambda:g.input_value('#pi').endswith('/etc')))
    # lost and changed
    tab('free'); time.sleep(.3); sh("pkill -KILL -f 'sshd.*scfree'"); ok('lost connection is reported',see('connection was lost')); g.keyboard.press('Enter'); ok('Enter connects again',see('root@') and until(lambda:g.evaluate('()=>ui.active.live')))
    stop(2391); sshd(2391,'host2'); sh("pkill -KILL -f 'sshd.*scfree'"); see('connection was lost'); time.sleep(.3); g.keyboard.press('Enter'); ok('changed identity stops with a warning',until(lambda:'identity of' in g.inner_text('#sheet'))); g.click('#sheet [data-shut]'); ok('not connected without your OK',see('identity changed')); g.keyboard.press('Enter'); until(lambda:g.is_visible('#ok') and 'Replace' in g.inner_text('#ok')); g.click('#ok'); ok('replacing the saved key connects',until(lambda:g.evaluate('()=>ui.active.live')) and (home/'.ssh/known_hosts').read_text().count(':2391 ')==1)
    # spreadsheet
    ok('layout is valid',g.evaluate('()=>ui.valid()')); import openpyxl; x=home/'data/hosts.xlsx'; time.sleep(.7); wb=openpyxl.load_workbook(x); flat=str([[c.value for c in r] for s in wb for r in s.iter_rows()]); ok('spreadsheet has the servers and no password','k8s-master-1' in flat and PW not in flat and 'open sesame' not in flat); wb['Hosts'].append([None,'from-excel','Lab','10.0.0.99','22']); wb.save(x); srv(); g.evaluate("()=>dispatchEvent(new Event('focus'))"); ok('a row added by hand appears',until(lambda:(g.is_visible('#sl') or srv()) and 'from-excel' in g.inner_text('#sl')),str(g.evaluate("()=>[ui.D().Hosts.map(h=>h.name).join(), document.querySelector('#toast').textContent, document.querySelector('#shade').style.display, document.querySelector('#sheet').textContent.slice(0,200)]")))
    g.emulate_media(color_scheme='light'); g.click('#left [data-t=gear]'); g.click('[data-v=light]'); time.sleep(.3); g.screenshot(path=str(shots/'7-light.png')); g.click('[data-v=dark]'); g.click('#pd'); srv()
    ids=g.evaluate('()=>ui.tabs().length'); 
    while g.locator('.tab [data-x],.nm [data-c]').count():
        g.locator('.tab [data-x],.nm [data-c]').first.evaluate('b=>b.click()'); time.sleep(.15)   # a narrow tab hides its close button
        if g.is_visible('#sheet .warn'): g.click('#sheet .warn')
    ok('closing every tab ends every connection',until(lambda:sh("pgrep -f 'sshd.*sc(free|none)'").stdout=='' ),sh("pgrep -af 'sshd.*sc'").stdout[:200]); g.screenshot(path=str(shots/'8-empty.png')); ok('no errors in the window',not errs,str(errs[:3])); b.close()
finally:
  dev.kill(); [stop(q) for q in (2391,2392)]
  for u in US: sh(f'pkill -KILL -u {u}; userdel -r {u}')
  sh('unlink /etc/sudoers.d/sctest; unlink /root/sconly/f; rmdir /root/sconly'); print((T/'err').read_text()[-1500:]); print(CNT,'checks,',fails,'failed')
