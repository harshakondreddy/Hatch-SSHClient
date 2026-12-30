# Drop target, upload over files with another owner or a symlink, and selection across folders. Needs what ui.py needs.
import pathlib
SRC=(pathlib.Path(__file__).parent/'ui.py').read_text(); HEAD=SRC[:SRC.index("    ok('empty list offers")]; ADD=SRC[SRC.index("    def srv("):SRC.index("    ok('empty list offers")]+SRC[SRC.index("    def add("):SRC.index("    add('k8s-master-1'")]; TAIL=SRC[SRC.index("finally:"):]
BODY=r'''
    def trust(): until(lambda:g.is_visible('#ok')); g.click('#ok')
    add('free','127.0.0.1:2391','scfree'); host('free'); trust(); see('scfree@'); until(lambda:g.evaluate('()=>ui.active.live'))
    H_='/home/scfree'; up=T/'send'; up.mkdir()
    def send(name,root):
        (up/name).write_text('new\n'); return g.evaluate("async a=>{const m=await import('/api.js');return m.api('upload',{id:ui.active.id,root:a[0],path:'/home/scfree',files:[a[1]]})}",[root,str(up/name)])
    st=lambda p: sh(f'stat -c %U:%G:%a {p}').stdout.strip()
    sh(f'echo old > {H_}/owned.txt; chown scask:scask {H_}/owned.txt; chmod 640 {H_}/owned.txt'); send('owned.txt',True)
    ok('upload as root keeps owner, group and mode',st(f'{H_}/owned.txt')=='scask:scask:640' and sh(f'cat {H_}/owned.txt').stdout=='new\n',st(f'{H_}/owned.txt'))
    for who,root in (('user',False),('root',True)):
        n=f'link-{who}'; sh(f'su scfree -c "echo old > {H_}/real-{who}; ln -s real-{who} {H_}/{n}"'); send(n,root)
        ok(f'upload over a symlink as {who} keeps the link',sh(f'test -L {H_}/{n}').returncode==0 and sh(f'cat {H_}/real-{who}').stdout=='new\n')
    sh(f'su scfree -c "mkdir -p {H_}/d1 {H_}/d2; touch {H_}/d1/logs {H_}/d2/logs"')
    g.click('#tools [data-t=dir]'); goto=lambda d:(g.fill('#pi',d),g.press('#pi','Enter'),until(lambda:g.input_value('#pi')==d and g.locator('.file[data-f=logs]').count()==1),time.sleep(.3))
    goto(H_+'/d1'); g.click('.file[data-f=logs]'); first=g.locator('.file.on').count(); goto(H_+'/d2')
    ok('selection is cleared when the folder changes',first==1 and g.locator('.file.on').count()==0 and g.is_disabled('#delf'))
    # a slow listing that answers after a newer one must not replace it: the list would show one folder and hold another
    sh(f'su scfree -c "mkdir -p {H_}/big && cd {H_}/big && seq 30000 | xargs touch"'); go=lambda d:(g.fill('#pi',d),g.press('#pi','Enter'))
    go(H_+'/big'); go(H_+'/d1'); until(lambda:g.locator('.file[data-f=logs]').count()==1 and g.input_value('#pi')==H_+'/d1'); time.sleep(8)
    held=g.evaluate('()=>[ui.active.view,ui.active.files.map(f=>f.name).slice(0,3)]'); g.click('.file[data-f=logs]')
    ok('a slow older listing does not replace the folder on screen',held==[H_+'/d1',['logs']] and g.locator('.file.on').count()==1,str(held))
    # a rename is for the folder it was asked in, even when the terminal has moved on before it is confirmed
    sh(f'su scfree -c "touch {H_}/d1/mine {H_}/d2/mine"'); g.evaluate('h=>ui.active.type(`cd ${h}/d1\\r`)',H_); until(lambda:g.input_value('#pi')==H_+'/d1'); g.click('#bre'); until(lambda:g.locator('.file[data-f=mine]').count()==1)
    g.click('.file[data-f=mine]',button='right'); g.click('#menu button:has-text("Rename")'); g.fill('#nm','kept'); g.evaluate('h=>ui.active.type(`cd ${h}/d2\\r`)',H_); until(lambda:g.input_value('#pi')==H_+'/d2'); g.click('#ok')
    ok('a rename stays in the folder it was asked in',until(lambda:pathlib.Path(H_+'/d1/kept').exists()) and pathlib.Path(H_+'/d2/mine').exists() and not pathlib.Path(H_+'/d2/kept').exists(),sh(f'ls {H_}/d1 {H_}/d2').stdout)
    # a file that arrives late does not replace a form opened meanwhile
    sh(f'su scfree -c "yes line | head -c 1900000 > {H_}/d2/a-big"'); g.click('#bre'); until(lambda:g.locator('.file[data-f=a-big]').count()==1)
    g.evaluate("()=>{document.querySelector('.file[data-f=a-big]').dispatchEvent(new MouseEvent('dblclick',{bubbles:true}));document.getElementById('newf').click()}")
    time.sleep(4); ok('a file read late does not replace a form opened meanwhile',g.is_visible('#nm') and not g.is_visible('#tx')); g.keyboard.press('Escape')
    g.click('#tools [data-t=dir]'); g.click('[data-t=right]'); until(lambda:g.evaluate('()=>[...ui.panes.values()].filter(p=>p.live).length==2')); see('scfree@')
    ent(f'cd {H_}/work'); until(lambda:g.evaluate('()=>ui.active.cwd')==H_+'/work'); g.locator('.pane .tt').first.click(); time.sleep(.3)
    r=g.evaluate("()=>{const r=[...document.querySelectorAll('.pane .tt')].at(-1).getBoundingClientRect();return [r.x+r.width/2,r.y+r.height/2]}")
    (up/'dropped.txt').write_text('d\n'); drop=lambda xy:g.evaluate('a=>window.uiEvent({ev:"drop",paths:[a[0]],x:a[1],y:a[2]})',[str(up/'dropped.txt'),*xy]); there=lambda:sh(f'ls {H_}/dropped.txt {H_}/work/dropped.txt 2>/dev/null').stdout
    drop(r); time.sleep(2); ok('a drop on a terminal uploads nothing',not there(),there().strip())
    g.click('#tools [data-t=dir]'); until(lambda:g.input_value('#pi')!=''); shown=pathlib.Path(g.input_value('#pi')); b_=g.locator('#files').bounding_box(); drop([b_['x']+b_['width']/2,b_['y']+b_['height']/2])
    ok('a drop on the Files panel uploads to the folder it shows',until(lambda:(shown/'dropped.txt').exists()),str(shown)+' '+there().strip()); ok('and the panel says it was uploaded',until(lambda:g.evaluate("()=>{const t=document.querySelector('#fp #tf');return !!t&&!t.hidden&&t.textContent.includes('Uploaded dropped.txt')}"),4000)); g.click('#tools [data-t=dir]')
    api=lambda c,a: g.evaluate("async x=>{const m=await import('/api.js');try{return {ok:await Promise.race([m.api(x[0],x[1]),new Promise((y,n)=>setTimeout(()=>n('TIMEOUT'),15000))])}}catch(e){return {err:String(e)}}}",[c,a])
    books=lambda: api('init',{})['ok']
    # a drop while the Servers screen is open uploads nothing
    g.click('#srv'); until(lambda:g.is_visible('#lib')); (up/'hidden.txt').write_text('h\n')
    g.evaluate('a=>window.uiEvent({ev:"drop",paths:[a],x:500,y:400})',str(up/'hidden.txt')); time.sleep(2)
    ok('a drop on the Servers screen uploads nothing',not sh(f'ls {H_}/hidden.txt {H_}/work/hidden.txt 2>/dev/null').stdout); g.click('#srv')
    # a file called name.part is not touched by a transfer
    sh(f'su scfree -c "echo keep > {H_}/mine.txt.part"'); send('mine.txt',False)
    ok('upload leaves a file called name.part alone',sh(f'cat {H_}/mine.txt.part').stdout=='keep\n')
    # no room left: splitting stops
    for i in range(14):
        g.evaluate('()=>{const b=document.querySelector("[data-t=right]");b&&b.click()}'); time.sleep(.5)
    narrow=g.evaluate('()=>Math.min(...[...document.querySelectorAll(".pane")].filter(e=>e.offsetParent).map(e=>e.getBoundingClientRect().width))')
    ok('no pane gets too narrow by splitting',narrow>=100,str(narrow))
    free=[h for h in books()['Hosts'] if h['name']=='free'][0]
    # servers that are each other's jump host
    hs=books()['Hosts']; api('save',{'sheet':'Hosts','rows':hs+[{'id':'ja','name':'ja','address':'127.0.0.1','port':'2391','user':'scfree','jump':'jb'},{'id':'jb','name':'jb','address':'127.0.0.1','port':'2391','user':'scfree','jump':'ja'}]})
    r=api('open',{'id':901,'host':'ja','cols':80,'rows':24}); ok('two servers that jump through each other say so','jump host' in r.get('err','').lower(),str(r)[:200])
    # a remote tunnel is off once the connection is gone
    api('save',{'sheet':'Tunnels','rows':[{'id':'t1','name':'r','host':free['id'],'kind':'Remote','local':'18099','target':'localhost:2398'}]}); api('tunnel',{'tunnel':'t1','on':True}); was=books()['up']
    sh('pkill -KILL -u scfree'); gone=until(lambda:books()['up']==[],30000)
    ok('a remote tunnel is off after the connection drops',was==['t1'] and gone,str(was))
    # a saved password is still there after a restart, and the window is only told that it exists
    api('login',{'id':'L1','password':'x1','key':'','phrase':''}); api('login',{'id':'L2','password':'','key':'-----BEGIN OPENSSH PRIVATE KEY-----\nx\n-----END OPENSSH PRIVATE KEY-----','phrase':''})
    api('save',{'sheet':'Logins','rows':[{'id':'L1','name':'a','user':'u','password':'x1'},{'id':'L2','name':'b','user':'u','kind':'text'}]})
    held=[l for l in books()['Logins'] if l['id']=='L1'][0].get('pw')
    dev.kill(); dev.wait(); dev=subprocess.Popen([DEV],env=E,stdout=subprocess.PIPE,stderr=open(T/'err2','w')); dev.stdout.readline(); g.reload(); g.wait_for_function('window.ui')
    L={l['id']:l for l in books()['Logins']}
    ok('a saved password is still there after a restart, and is not sent to the window',held=='yes' and L['L1'].get('pw')=='yes' and 'password' not in L['L1'],str(L['L1']))
    ok('a lost pasted key says so',L['L2'].get('gone')=='yes',str(L['L2']))
'''
exec(compile(HEAD+ADD+BODY+TAIL,'fixes','exec'))
