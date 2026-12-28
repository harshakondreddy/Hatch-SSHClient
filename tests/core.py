# What the core gained for the new design: group settings, environment variables, agent forwarding, telnet, files
# without SFTP, session logs, saved output, new SSH keys, run-on-open and Kubernetes. Needs what ui.py needs.
import pathlib
SRC=(pathlib.Path(__file__).parent/'ui.py').read_text(); HEAD=SRC[:SRC.index("    ok('empty list offers")]; TAIL=SRC[SRC.index("finally:"):]
# The app keeps the Mac's ssh-agent, so this one gets an agent with the test key.
HEAD=HEAD.replace("E.pop('SSH_AUTH_SOCK',None)","E['SSH_AUTH_SOCK']=str(T/'agent'); sh(f'ssh-agent -a {T}/agent >/dev/null; SSH_AUTH_SOCK={T}/agent ssh-add {T}/user')")
BODY=r'''
    import openpyxl,base64,socketserver
    def api(cmd,a={}): return g.evaluate("async ([c,a])=>{const m=await import('/api.js');try{return {ok:await m.api(c,a)}}catch(e){return {err:String(e)}}}",[cmd,a])
    def reload(): g.reload(); g.wait_for_function('window.ui'); time.sleep(.4)
    def closeall():
        for _ in range(30):
            if not g.locator('.tab [data-x],.nm [data-c]').count(): break
            g.locator('.tab [data-x],.nm [data-c]').first.click(force=True); time.sleep(.2); g.is_visible('#sheet .warn') and g.click('#sheet .warn')
    def trust():
        if until(lambda:g.is_visible('#ok') and 'First time' in g.inner_text('#sheet'),4000): g.click('#ok')
    def H1(i,name,port=2391,user='scfree',**kw): return dict({'id':i,'name':name,'address':'127.0.0.1','port':str(port),'user':user,'group':'Lab'},**kw)
    # a server that has no SFTP at all
    (T/'c2472').write_text(f'Port 2472\nListenAddress 127.0.0.1\nHostKey {T}/host\nPidFile {T}/p2472\nUsePAM yes\nStrictModes no\n'); sh(f'/usr/sbin/sshd -f {T}/c2472')
    # a telnet server that echoes, and notes what the app sent
    got=bytearray()
    class Tel(socketserver.BaseRequestHandler):
        def handle(s):
            s.request.sendall(bytes([255,251,1, 255,251,3, 255,253,31, 255,253,24])+b'switch login: ')
            while True:
                d=s.request.recv(4096)
                if not d: return
                got.extend(d)
                if b'\r' in d: s.request.sendall(b'\r\nhello-from-switch\r\nswitch# ')
                elif d[0]!=255: s.request.sendall(d)
    socketserver.ThreadingTCPServer.allow_reuse_address=True; tel=socketserver.ThreadingTCPServer(('127.0.0.1',2423),Tel); tel.daemon_threads=True; threading.Thread(target=tel.serve_forever,daemon=True).start()
    hosts=[H1('h1','grouped',group='Env',after='echo own-after'), H1('h2','plain'), H1('h3','scpset',files='scp'), H1('h4','nosftp',2472), H1('h5','switch',2423,proto='telnet'), H1('h6','farswitch',2423,proto='telnet',jump='plain'), H1('h7','agent',forward='yes',env='ONE=1'), H1('h8','cp',files='sftp')]
    ok('saves the new columns',api('save',{'sheet':'Hosts','rows':hosts}).get('ok',{}).get('Hosts',[{}])[4].get('proto')=='telnet')
    r=api('save',{'sheet':'Groups','rows':[{'name':'Env','env':"STAGE=lab\nexport GREETING='a b'\nbad line\n",'after':'echo group-$STAGE','root':True,'forward':True}]}); ok('saves group settings',r.get('ok',{}).get('Groups',[{}])[0].get('root')=='yes',str(r)[:200])
    time.sleep(.3); wb=openpyxl.load_workbook(home/'data/hosts.xlsx'); ok('the spreadsheet has the new sheets',{'Groups','Clusters'}<=set(wb.sheetnames) and {'env','forward','proto','files'}<={c.value for c in wb['Hosts'][1]})
    reload()
    # group settings, variables, agent
    host('grouped'); trust(); ok('the group makes the server become root',see('root@')); ok('group then server startup commands',see('own-after') and 'group-lab' in txt()); ent('clear; echo "[$STAGE][$GREETING]"'); ok('group variables reach the root shell',see('[lab][a b]')); ent('clear; ssh-add -l'); ok('the forwarded agent works as root',see('256 SHA256')); closeall()
    host('agent'); see('scfree@'); ent('clear; echo v=$ONE; ssh-add -l'); ok('server variables and agent forwarding',see('v=1') and see('256 SHA256')); closeall()
    host('plain'); see('scfree@'); ent('clear; echo agent=${SSH_AUTH_SOCK:-none}'); ok('no forwarding unless asked',see('agent=none'))
    # run on open
    r=g.evaluate("()=>{const x=ui.connect?ui.connect('h2',{run:'echo ran-$((6*7))'}):null;return !!ui.connect}")
    if r: ok('a command given with the connection runs',see('ran-42'))
    closeall()
    # session logs
    host('plain'); see('scfree@'); ent('clear; printf "\\033[31mlog-marker-%s\\033[0m\\n" $((100+23))'); see('log-marker-123'); closeall(); time.sleep(.5)
    L=api('logs')['ok']; mine=[x for x in L if x['name']=='plain']; t=api('log_read',{'id':mine[0]['id']})['ok'] if mine else ''
    ok('the session is logged as plain text',bool(mine) and 'log-marker-123\n' in t and '\x1b' not in t,repr(t[-300:])); files_=list((home/'data/logs').iterdir()); ok('log files are private',all(f.stat().st_mode&0o777==0o600 for f in files_)); ok('no password in any log',all(PW not in f.read_text(errors='replace') for f in files_))
    ok('a log id cannot leave the folder','err' in api('log_read',{'id':'../hosts'}))
    api('log_drop',{'id':mine[0]['id']}); ok('one log can be deleted',mine[0]['id'] not in [x['id'] for x in api('logs')['ok']]); api('log_drop',{}); ok('and all of them',api('logs')['ok']==[])
    s=g.evaluate("()=>ui.D().Settings"); api('save',{'sheet':'Settings','rows':[x for x in s if x['id']!='logs']+[{'id':'logs','value':'false'}]}); reload(); host('plain'); see('scfree@'); closeall(); ok('recording can be switched off',api('logs')['ok']==[]); api('save',{'sheet':'Settings','rows':[x for x in s if x['id']!='logs']+[{'id':'logs','value':'true'}]}); reload()
    # saved output, clipboard
    a=api('save_output',{'name':'box.log','text':'one'})['ok']; b2=api('save_output',{'name':'box.log','text':'two'})['ok']; ok('output goes to Downloads without overwriting',a=='Downloads/box.log' and b2!=a and (home/'Downloads/box.log').read_text()=='one\n' and (home/b2).read_text()=='two\n',a+' '+b2); ok('the clipboard answers with text',isinstance(api('clipboard').get('ok'),str))
    # new keys
    k=api('keygen',{'name':'id_new','kind':'ed25519','phrase':'pass word 9'}); ok('new ED25519 key with a passphrase',k.get('ok',{}).get('public','').startswith('ssh-ed25519 ') and k['ok']['phrase'] and k['ok']['file']=='~/.ssh/id_new',str(k)); ok('the passphrase opens it',sh(f"ssh-keygen -y -P 'pass word 9' -f {home}/.ssh/id_new").returncode==0 and sh(f"ssh-keygen -y -P '' -f {home}/.ssh/id_new").returncode!=0); ok('the helper is removed',not list((home/'data').glob('askpass-*')))
    before=(home/'.ssh/id_new').read_text(); ok('an existing key is never overwritten','err' in api('keygen',{'name':'id_new','kind':'ed25519','phrase':''}) and (home/'.ssh/id_new').read_text()==before); ok('nor the default key','err' in api('keygen',{'name':'id_ed25519','kind':'ed25519','phrase':''})); ok('a name with a path is refused','err' in api('keygen',{'name':'../x','kind':'ed25519','phrase':''}))
    k=api('keygen',{'name':'id_old','kind':'rsa','phrase':''}); ok('new RSA key',k.get('ok',{}).get('public','').startswith('ssh-rsa ') and sh(f"ssh-keygen -lf {home}/.ssh/id_old").stdout.startswith('4096'),str(k))
    # telnet
    host('switch'); ok('telnet connects and says it is not encrypted',see('switch login:') and see('not encrypted')); g.keyboard.type('admin'); g.keyboard.press('Enter'); ok('typing and answers work',see('hello-from-switch') and b'admin\r\x00' in bytes(got)); ok('terminal type and window size are offered',bytes([255,251,31]) in bytes(got) and bytes([255,251,24]) in bytes(got)); closeall()
    host('farswitch'); trust(); ok('telnet through a jump host',see('switch login:')); closeall()
    # files without SFTP, and set to SCP
    up=T/'up'; (up/'d/sub').mkdir(parents=True); (up/'d/sub/x.bin').write_bytes(os.urandom(2_000_000)); (up/'d/run.sh').write_text('#!/bin/sh\n'); os.chmod(up/'d/run.sh',0o755)
    for n,(hid,label) in enumerate([('h4','a server without SFTP'),('h3','a server set to SCP')]):
        i=900+n; g.evaluate("a=>{window.op=import('/api.js').then(m=>m.api('open',a)).then(ok=>({ok}),e=>({err:String(e)}))}",{'id':i,'host':hid,'files':True,'cols':80,'rows':24}); trust() if hid=='h4' else None; r=g.evaluate('()=>window.op')
        ok(f'{label}: files open over SCP',r.get('ok',{}).get('scp') is True,str(r))
        base=f'/home/scfree/s{n}'; q=lambda c,**a: api(c,dict({'id':i},**a))
        ok('mkdir',('ok' in q('mkdir',path=base)) and os.path.isdir(base))
        ok('upload a folder',q('upload',path=base,files=[str(up/'d')]).get('ok')==2 and pathlib.Path(base+'/d/sub/x.bin').read_bytes()==(up/'d/sub/x.bin').read_bytes())
        ok('modes and owner are right',sh(f'stat -c "%a %U" {base}/d/run.sh').stdout.strip()=='755 scfree'); ok('no part files stay',not list(pathlib.Path(base).rglob('*.part')))
        sh(f"ln -s d {base}/link; touch '{base}/two words' '{base}/.dot'")
        L={f['name']:f for f in q('ls',path=base)['ok']['files']}; ok('list shows folders, links, spaces and dot files',L['d']['dir'] and L['link']['link'] and L['link']['dir'] and 'two words' in L and '.dot' in L,str(list(L)))
        f=base+'/n.txt'; r=q('write',path=f,text='héllo\n',new=True); ok('write a new file',pathlib.Path(f).read_text()=='héllo\n',str(r)); v=q('read',path=f)['ok']; ok('read it back',v['text']=='héllo\n')
        os.chmod(f,0o640); time.sleep(1.1); pathlib.Path(f).write_text('theirs\n'); ok('a change made meanwhile is noticed',q('write',path=f,text='mine\n',time=v['time']).get('ok',{}).get('changed') is True and pathlib.Path(f).read_text()=='theirs\n')
        q('write',path=f,text='mine\n',force=True); ok('saving keeps the mode',pathlib.Path(f).read_text()=='mine\n' and sh(f'stat -c %a {f}').stdout.strip()=='640')
        ok('chmod',('ok' in q('chmod',path=f,mode=0o600)) and sh(f'stat -c %a {f}').stdout.strip()=='600'); ok('rename refuses a taken name','err' in q('rename',path=f,to=base+'/two words')); ok('rename',('ok' in q('rename',path=f,to=base+'/m m.txt')) and os.path.exists(base+'/m m.txt'))
        r=q('download',files=[base+'/d']); at=pathlib.Path(r['ok'][0]) if 'ok' in r else None; ok('download a folder',bool(at) and (at/'sub/x.bin').read_bytes()==(up/'d/sub/x.bin').read_bytes(),str(r))
        ok('delete, and not the protected folders',('ok' in q('rm',path=base+'/d')) and not os.path.exists(base+'/d') and 'err' in q('rm',path='/home'))
        ok('a missing file says so','does not exist' in q('read',path=base+'/nope').get('err',''))
        ok('as root',q('ls',path='/root/sconly',root=True).get('ok',{}).get('files',[{}])[0].get('name')=='f' and q('read',path='/root/sconly/f',root=True)['ok']['text']=='secret-root\n'); ok('not as you','err' in q('read',path='/root/sconly/f'))
    api('open',{'id':910,'host':'h8','files':True,'cols':80,'rows':24}); pathlib.Path('/home/scfree/c.txt').write_text('across\n'); sh('mkdir -p /home/scfree/to1 /home/scfree/to2; chown scfree: /home/scfree/to1 /home/scfree/to2 /home/scfree/c.txt')
    ok('copy from SCP to SFTP',api('copy',{'id':901,'to':910,'path':'/home/scfree/c.txt','dir':'/home/scfree/to1'}).get('ok')==1 and pathlib.Path('/home/scfree/to1/c.txt').read_text()=='across\n')
    ok('and from SFTP to SCP',api('copy',{'id':910,'to':900,'path':'/home/scfree/c.txt','dir':'/home/scfree/to2'}).get('ok')==1 and pathlib.Path('/home/scfree/to2/c.txt').read_text()=='across\n')
    for i in (900,901,910): api('close',{'id':i})
    # Kubernetes, with a stand-in for kubectl
    K=pathlib.Path('/usr/local/bin/kubectl'); log=pathlib.Path('/tmp/sc-kube.log'); log.write_text(''); os.chmod(log,0o666)
    pods={'items':[{'metadata':{'name':'web-1','namespace':'shop','creationTimestamp':'2026-01-01T00:00:00Z'},'spec':{'containers':[{}],'nodeName':'n1'},'status':{'phase':'Running','containerStatuses':[{'ready':False,'restartCount':3,'state':{'waiting':{'reason':'CrashLoopBackOff'}}}]}}]}
    sec={'metadata':{'name':'db','namespace':'shop'},'type':'Opaque','data':{'password':base64.b64encode(b's3cret-val').decode()}}
    (T/'pods.json').write_text(json.dumps(pods)); (T/'sec.json').write_text(json.dumps(sec)); (T/'secs.json').write_text(json.dumps({'items':[sec]})); [os.chmod(T/x,0o644) for x in ('pods.json','sec.json','secs.json')]
    K.write_text(f"""#!/bin/sh
echo "$@" >> /tmp/sc-kube.log
for a in "$@"; do case "$a" in --kubeconfig=/dev/stdin) echo "STDIN $(cat)" >> /tmp/sc-kube.log;; esac; done
for a in "$@"; do case ",$a," in *,pvcs,*) echo 'error: the server does not have a resource type "pvcs"' >&2; exit 1;; esac; done
case "$1 $2" in
 "get persistentvolumeclaims") echo '{{"items":[{{"metadata":{{"name":"data","namespace":"shop"}},"status":{{"phase":"Bound"}}}}]}}';;
 "get pods") case "$*" in *custom-columns*) echo shop;; *) cat {T}/pods.json;; esac;;
 "get secrets") cat {T}/secs.json;;
 "get secret") case "$*" in *"-o yaml"*) printf 'apiVersion: v1\\ndata:\\n  password: czNjcmV0LXZhbA==\\nkind: Secret\\n';; *) cat {T}/sec.json;; esac;;
 "get namespaces") echo '{{"items":[{{"metadata":{{"name":"shop"}},"status":{{"phase":"Active"}}}}]}}';;
 get*) printf 'Pod   shop   web-1\\nNamespace   <none>   shop\\n';;
 logs*) echo "log line one";; describe*) echo "Name: web-1";; exec*) echo exec-called;;
esac
"""); os.chmod(K,0o755)
    cl=[{'id':'c1','source':'server','name':'lab','host':'h2','context':'ctx1','config':''},{'id':'c2','source':'file','name':'filec','config':'~/.kube/conf'},{'id':'c3','source':'paste','name':'pastec','context':'p'}]
    ok('saves clusters',len(api('save',{'sheet':'Clusters','rows':cl}).get('ok',{}).get('Clusters',[]))==3); (home/'.kube').mkdir(exist_ok=True); (home/'.kube/conf').write_text('x\n'); reload()
    for c,label in (('c1','on a server'),('c2','with a file')):
        o=api('kube',{'cluster':c,'kind':'overview'}); ok(f'kubectl {label}: namespaces and counts',o.get('ok',{}).get('namespaces')==['shop'] and o['ok']['counts']['pods']==1,str(o)[:200])
        p_=api('kube',{'cluster':c,'kind':'pods'}).get('ok',[{}])[0]; ok('pod rows',(p_.get('status'),p_.get('ready'),p_.get('restarts'),p_.get('node'))==('CrashLoopBackOff','0/1',3,'n1'),str(p_))
    ok('volume claims are asked for by their real name',api('kube',{'cluster':'c1','kind':'pvcs'}).get('ok',[{}])[0].get('status')=='Bound')
    ok('the context is passed on','--context=ctx1' in log.read_text()); ok('namespace counts its pods',api('kube',{'cluster':'c1','kind':'namespaces'})['ok'][0]['pods']==1)
    s1=api('kube',{'cluster':'c1','kind':'secrets'})['ok'][0]; ok('secret rows have keys, no values',s1['keys']=='password' and 's3cret' not in str(s1) and sec['data']['password'] not in str(s1))
    a=dict(cluster='c1',kind='secrets',ns='shop',name='db'); ok('show values decodes',api('kube_text',dict(a,what='values'))['ok']==[{'key':'password','value':'s3cret-val'}]); y=api('kube_text',dict(a,what='yaml'))['ok']; ok('secret YAML hides values','czNj' not in y and 'password: (hidden' in y,y)
    ok('logs and describe',api('kube_text',{'cluster':'c1','kind':'pods','ns':'shop','name':'web-1','what':'logs'})['ok'].strip()=='log line one' and 'Name: web-1' in api('kube_text',{'cluster':'c1','kind':'pods','ns':'shop','name':'web-1','what':'describe'})['ok'])
    ok('a strange name is refused','err' in api('kube_text',{'cluster':'c1','kind':'pods','ns':'shop','name':'x;id','what':'logs'}))
    ok('a paste cluster without its text asks to paste again','paste it again' in api('kube',{'cluster':'c3','kind':'pods'}).get('err',''))
    ok('pasted text goes on the input',api('kube',{'cluster':'c3','kind':'pods','config':'PASTED-KEY'}).get('ok') and 'STDIN PASTED-KEY' in log.read_text()); ok('and into no file',sh(f'grep -rl PASTED-KEY {home}').stdout=='')
    # A pod shell or live logs with a pasted kubeconfig: a private file while that terminal is open
    out=pathlib.Path('/tmp/sc-key'); out.unlink(missing_ok=True)
    api('open',{'id':930,'host':'local','cols':200,'rows':24,'kube':'PASTED-TERM','run':'{ stat -c %a "$HATCH_KUBECONFIG"; cat "$HATCH_KUBECONFIG"; echo; echo "$HATCH_KUBECONFIG"; } > /tmp/sc-key'})
    for _ in range(50):
        if out.exists() and out.read_text().count('\n')==3: break
        time.sleep(.1)
    got=out.read_text().split('\n') if out.exists() else ['','','']; ok('a terminal gets the pasted kubeconfig, private',got[0]=='600' and got[1]=='PASTED-TERM' and pathlib.Path(got[2]).exists(),str(got))
    api('close',{'id':930})
    for _ in range(50):
        if not pathlib.Path(got[2] or '/none').exists(): break
        time.sleep(.1)
    ok('and the file goes when the terminal closes',bool(got[2]) and not pathlib.Path(got[2]).exists()); out.unlink(missing_ok=True)
    # A k3s server: no kubectl of its own, and the admin kubeconfig in k3s's place
    stub=K.read_text(); K.unlink(); S=pathlib.Path('/usr/local/bin/sc-stub'); S.write_text(stub); os.chmod(S,0o755)
    k3s=pathlib.Path('/usr/local/bin/k3s'); k3s.write_text('#!/bin/sh\necho "K3S $KUBECONFIG $1" >> /tmp/sc-kube.log\nshift; exec /usr/local/bin/sc-stub "$@"\n'); os.chmod(k3s,0o755)
    Y=pathlib.Path('/etc/rancher/k3s/k3s.yaml'); had=Y.exists(); Y.parent.mkdir(parents=True,exist_ok=True); Y.write_text('x\n'); os.chmod(Y,0o644); log.write_text('')
    api('kube_close',{'cluster':'c1'}); r=api('kube',{'cluster':'c1','kind':'pods'}); ok('a k3s server without kubectl works',r.get('ok',[{}])[0].get('status')=='CrashLoopBackOff' and 'K3S /etc/rancher/k3s/k3s.yaml kubectl' in log.read_text(),str(r)[:200]+log.read_text()[:200])
    k3s.unlink(); S.unlink(); had or Y.unlink()
    # A cluster that does not answer says what to do about it
    for addr,want in (('127.0.0.1:6443','Change the server line'),('10.1.2.3:6443','connect the VPN')):
        K.write_text(f'#!/bin/sh\necho "The connection to the server {addr} was refused - did you specify the right host or port?" >&2; exit 1\n'); os.chmod(K,0o755)
        e=api('kube',{'cluster':'c2','kind':'pods'}).get('err',''); ok(f'no answer from {addr} says what to do',want in e,e)
    K.write_text(stub); os.chmod(K,0o755)
    # What the shell's startup files set is there for kubectl, as in a terminal, and what they print is left out
    rc=pathlib.Path('/home/scfree/.bashrc'); had_rc=rc.read_text() if rc.exists() else None
    rc.write_text((had_rc or '')+"\necho noise-from-bashrc\nread -p 'Name? ' who\nsleep 25 &\ntrap 'echo bye-from-bashrc' EXIT\nexport KUBECONFIG=/from/bashrc\ncase $- in *i*) export SC_RC=from-rc; alias kubectl='kubectl --sc-alias';; esac\n")
    K.write_text(stub.replace('#!/bin/sh\n','#!/bin/sh\necho "RC=$SC_RC $*" >> /tmp/sc-kube.log\n[ "$1" = --sc-alias ] && shift\n',1)); os.chmod(K,0o755); log.write_text('')
    api('save',{'sheet':'Clusters','rows':[dict(cl[0],config='/set/in/hatch')]+cl[1:]}); api('kube_close',{'cluster':'c1'}); t=time.time(); r=api('kube',{'cluster':'c1','kind':'pods'}); took=time.time()-t; seen=log.read_text()
    ok('kubectl gets what the shell sets up',r.get('ok',[{}])[0].get('status')=='CrashLoopBackOff' and 'RC=from-rc' in seen and '--sc-alias' in seen,str(r)[:200]+seen[:300])
    ok('startup files that ask, trap or leave a program running do not spoil or stall it',r.get('ok') and took<15,f'{took:.0f}s {str(r)[:200]}'); ok('a kubeconfig set in Hatch still wins over the shell','--kubeconfig=/set/in/hatch' in seen,seen[:300]); api('save',{'sheet':'Clusters','rows':cl})
    rc.write_text(had_rc) if had_rc is not None else rc.unlink(); K.write_text(stub); os.chmod(K,0o755)
    # A connection that went dead without closing, as after sleep or a VPN drop
    api('kube',{'cluster':'c1','kind':'pods'}); sh("pkill -STOP -f 'sshd.*scfre[e]'"); t=time.time(); e=api('kube',{'cluster':'c1','kind':'pods'}).get('err',''); took=time.time()-t; sh("pkill -CONT -f 'sshd.*scfre[e]'")
    ok('a server that stopped answering says so in seconds','does not answer' in e and took<20,f'{took:.0f}s {e}'); ok('and the next look connects again',api('kube',{'cluster':'c1','kind':'pods'}).get('ok'))
    for c in ('c1','c2','c3'): api('kube_close',{'cluster':c})
    ok('disconnecting lets the server connection go',until(lambda:sh("pgrep -f 'sshd.*scfre[e]'").stdout=='',6000),sh("pgrep -af 'sshd.*scfre[e]'").stdout[:200])
    K.unlink(); e1=api('kube',{'cluster':'c1','kind':'pods'}).get('err',''); e2=api('kube',{'cluster':'c2','kind':'pods'}).get('err',''); ok('without kubectl it says so plainly','kubectl is not installed on plain' in e1 and 'kubectl is not installed on this Mac' in e2,e1+' | '+e2); api('kube_close',{'cluster':'c1'})
    ok('no errors in the window',not errs,str(errs[:3])); tel.shutdown(); b.close()
'''
TAIL=TAIL.replace("for q in (2391,2392)","for q in (2391,2392,2472)").replace("dev.kill();","dev.kill(); sh(f'pkill -f \"ssh-agent -a {T}\"; rm -f /usr/local/bin/kubectl /tmp/sc-kube.log');")
exec(compile(HEAD+BODY+TAIL,'core','exec'))
