# What the pre-release testers found, each checked against the real core. Same setup as ui.py.
import pathlib
SRC=pathlib.Path(__file__).parent.joinpath('ui.py').read_text()
HEAD=SRC[:SRC.index("    ok('empty list offers")]; TAIL=SRC[SRC.index("finally:"):]
BODY=r'''
    def api(cmd,a={}): return g.evaluate("async ([c,a])=>{const m=await import('/api.js');try{return {ok:await m.api(c,a)}}catch(e){return {err:String(e)}}}",[cmd,a])
    def reload(): g.reload(); g.wait_for_function('window.ui'); time.sleep(.5)
    def trust():
        if until(lambda:g.is_visible('#ok') and 'First time' in g.inner_text('#sheet'),3000): g.click('#ok')
    def H1(i,name,port=2391,user='scfree',**kw): return dict({'id':i,'name':name,'address':'127.0.0.1','port':str(port),'user':user,'group':'Lab'},**kw)
    live=lambda: g.evaluate('()=>[...ui.panes.values()].filter(p=>p.live).length')
    panes=lambda: g.evaluate('()=>ui.panes.size')
    def closeall():
        for _ in range(40):
            if not panes(): break
            g.locator('.tab [data-x],.nm [data-c]').first.click(force=True); time.sleep(.15); g.is_visible('#sheet .warn') and g.click('#sheet .warn')
    def save(hosts): return api('save',{'sheet':'Hosts','rows':hosts})
    silent=socket.socket(); silent.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1); silent.bind(('127.0.0.1',2425)); silent.listen(8)
    base=[H1('r1','edited'), H1('r2','many'), H1('r3','rootg',group='Rooted'), H1('r4','mute',2425), H1('r5','scpx',files='scp'), H1('r6','asks',user='scask')]
    save(base); api('save',{'sheet':'Groups','rows':[{'name':'Rooted','root':True}]}); reload()

    # an edited server gets a new connection
    host('edited'); trust(); see('scfree@')
    save([H1('r1','edited',user='scask')]+base[1:])   # the core reads the list itself
    host('edited'); g.is_visible('#sheet .main') and g.click('#sheet .main'); ok('an edited server connects with its new user',see('scask@'),txt()[-200:]); closeall()
    save(base)

    # a session the server ends stays on screen; a typed exit closes it
    host('many'); see('scfree@'); ent('clear; echo keep-me'); see('keep-me'); ent('TMOUT=2')
    ok('an idle logout keeps the pane and its output',see('Session ended',12000) and panes()==1 and 'keep-me' in txt(),txt()[-200:])
    closeall(); host('many'); see('scfree@'); ent('exit'); ok('a typed exit closes the pane',until(lambda:panes()==0),str(panes()))

    # files still open with more terminals than one connection allows
    for i in range(11): g.evaluate("()=>ui.connect('r2')"); time.sleep(.2)
    ok('eleven terminals on one server',until(lambda:live()==11,30000),str(live()))
    files(); ok('the file list opens with eleven terminals',until(lambda:'big.txt' in side(),12000),side()[-200:]); files(False); closeall()

    # questions show over Run on many, and the results stay
    srv(); g.click('#rm0'); g.fill('#mc','id -u'); g.click('#mr0'); g.click('#mn'); g.check('#sheet .picks input[value=r6]'); g.click('#sheet #ok')
    ok('the password question shows over Run on many',until(lambda:g.is_visible('#sheet input[type=password]'),12000),g.inner_text('#sheet')[:150])
    g.keyboard.type(PW); g.keyboard.press('Enter')
    ok('Run on many comes back with the result',until(lambda:g.is_visible('#mr') and re.search(r'\b0\b',g.inner_text('#mr')) is not None,12000),g.inner_text('#sheet')[-200:])
    g.click('#sheet [data-shut]')

    # a group that becomes root does not run typed-ahead keys first
    srv(); g.locator('.srv').filter(has=g.locator('b:text-is("rootg")')).first.dblclick(); g.keyboard.type('echo early-$EUID\n'); trust()
    ok('group root is reached',see('root@',15000)); time.sleep(1); ok('keys typed while connecting did not run as the user','early-1' not in txt(),txt()[-200:]); closeall()

    # a server that never speaks SSH gives up
    g.evaluate("()=>ui.connect('r4')"); ok('a silent server gives an error',see('did not answer as an SSH server',30000),txt()[-200:]); closeall()

    # closing while connecting leaves no question behind
    (T/'c2426').write_text(f'Port 2426\nListenAddress 127.0.0.1\nHostKey {T}/host2\nPidFile {T}/p2426\nStrictModes no\n'); sh(f'/usr/sbin/sshd -f {T}/c2426')
    save(base+[H1('r7','fresh',2426)]); reload()
    g.evaluate("()=>{const p=ui.connect('r7')}"); time.sleep(.05); closeall(); time.sleep(3)
    ok('no question after the tab is closed',not g.is_visible('#sheet'),g.inner_text('body')[:100] if g.is_visible('#sheet') else '')
    g.is_visible('#sheet') and g.keyboard.press('Escape'); sh(f'kill $(cat {T}/p2426)')

    # saving in the editor keeps a hard link and writes the whole file
    host('many'); see('scfree@'); ent('clear; printf "one\\ntwo\\n" > h1; ln h1 h2; echo made'); see('made')
    pane=g.evaluate('()=>ui.active.id'); files(); until(lambda:'big.txt' in side(),9000)
    r=api('write',{'id':pane,'root':False,'path':'/home/scfree/h1','text':'three\n'})
    ok('a save keeps the hard link',sh('cat /home/scfree/h2').stdout=='three\n' and sh('stat -c %h /home/scfree/h1').stdout.strip()=='2',str(r)+sh('ls -li /home/scfree/h*').stdout)
    ok('no copy is left beside it',sh('ls /home/scfree | grep -c sshclient').stdout.strip()=='0')
    files(False); closeall()

    # the SCP list keeps odd names apart, and deleting one leaves the other
    sh("mkdir -p /home/scfree/odd/d \"/home/scfree/odd/d$(printf '\\r')\"; chown -R scfree: /home/scfree/odd")
    host('scpx'); see('scfree@'); pane=g.evaluate('()=>ui.active.id'); files(); time.sleep(1)
    names=sorted(f['name'] for f in api('ls',{'id':pane,'root':False,'path':'/home/scfree/odd'}).get('ok',{}).get('files',[]))
    ok('SCP lists a name ending in a return as it is',names==['d','d\r'],str(names))
    api('rm',{'id':pane,'root':False,'path':'/home/scfree/odd/d\r'}); ok('deleting it leaves the other folder',os.path.isdir('/home/scfree/odd/d') and not os.path.exists('/home/scfree/odd/d\r'))
    files(False); closeall()

    # Kubernetes: a user allowed into one namespace, and the text views
    K=pathlib.Path('/usr/local/bin/kubectl')
    pods='{"items":[{"metadata":{"name":"web-1","namespace":"shop","creationTimestamp":"2026-01-01T00:00:00Z"},"spec":{"containers":[{}]},"status":{"phase":"Running"}}]}'
    (T/'pods.json').write_text(pods); os.chmod(T/'pods.json',0o644)
    K.write_text(f"""#!/bin/sh
case "$*" in *" -A "*|*" -A") echo 'Error from server (Forbidden): pods is forbidden at the cluster scope' >&2; exit 1;; esac
case "$1 $2" in
 "get pods") cat {T}/pods.json;;
 "get namespaces") echo 'forbidden' >&2; exit 1;;
 get*) printf 'Pod   shop   web-1\\n';;
 describe*) echo "Name: web-1";; logs*) echo "log line one";;
esac
"""); os.chmod(K,0o755)
    (home/'.kube').mkdir(exist_ok=True); (home/'.kube/conf').write_text('x\n')
    api('save',{'sheet':'Clusters','rows':[{'id':'c1','source':'file','name':'limited','config':'~/.kube/conf'}]}); reload()
    srv('kube'); g.locator('#kl .srv').first.dblclick()
    ok('a user limited to one namespace sees its pods',until(lambda:'web-1' in g.inner_text('#kube .ktable'),9000),g.inner_text('#kube')[:200] if g.is_visible('#kube') else '')
    g.click('#kube .kr[data-i]'); g.click('#kube .kfoot [data-a=describe]')
    ok('Describe shows the text',until(lambda:g.is_visible('#kout') and 'Name: web-1' in g.inner_text('#kout')))
    g.keyboard.press('Escape'); g.click('#kube .kfoot [data-a=logs]'); ok('Logs shows the text',until(lambda:g.is_visible('#kout') and 'log line one' in g.inner_text('#kout')))
    g.keyboard.press('Escape'); K.unlink()
    # found by hand on the Mac screen
    save(base); api('save',{'sheet':'Clusters','rows':[]}); reload()
    srv(); g.fill('#hq','many')
    ok('a saved name offers no quick connect',g.locator('#sl .quick').count()==0,g.inner_text('#sl')[:200])
    srow('many').dblclick(); trust(); see('scfree@'); srv()
    ok('the server search starts empty again',g.input_value('#hq')=='',g.input_value('#hq'))
    srow('edited').click(); g.click('#ns'); g.click('#sheet summary'); g.select_option('#hy','telnet')
    ok('Telnet hides the login and after-login settings',not g.is_visible('#has') and not g.is_visible('#sheet .after') and not g.is_visible('#hz'))
    g.select_option('#hy',''); ok('SSH shows them again',g.is_visible('#has') and g.is_visible('#sheet .after'))
    g.keyboard.press('Escape'); closeall(); host('many'); see('scfree@'); ent('clear; cat -v'); time.sleep(.5)
    g.keyboard.press('Meta+f'); g.wait_for_selector('.pane.on .fb input',state='visible'); g.keyboard.press('Escape'); time.sleep(.3); ent('after-find')
    see('after-find'); ok('Escape in Find sends nothing to the server','^[' not in txt(),txt()[-200:]); g.keyboard.press('Control+c'); closeall()
    ok('no errors in the page',not errs,str(errs[:3]))
    silent.close()
'''
TAIL=TAIL.replace("dev.kill();","dev.kill(); sh('rm -f /usr/local/bin/kubectl');")
exec(compile(HEAD+BODY+TAIL,'review','exec'),{'__file__':str(pathlib.Path(__file__).resolve()),'__name__':'review'})
