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
    g.click('#left [data-t=dir]'); goto=lambda d:(g.fill('#pi',d),g.press('#pi','Enter'),until(lambda:g.input_value('#pi')==d and g.locator('.file[data-f=logs]').count()==1),time.sleep(.3))
    goto(H_+'/d1'); g.click('.file[data-f=logs]'); first=g.locator('.file.on').count(); goto(H_+'/d2')
    ok('selection is cleared when the folder changes',first==1 and g.locator('.file.on').count()==0 and g.is_disabled('#delf'))
    g.click('#left [data-t=dir]'); g.click('[data-t=right]'); until(lambda:g.evaluate('()=>[...ui.panes.values()].filter(p=>p.live).length==2')); see('scfree@')
    ent(f'cd {H_}/work'); until(lambda:g.evaluate('()=>ui.active.cwd')==H_+'/work'); g.locator('.pane .tt').first.click(); time.sleep(.3)
    r=g.evaluate("()=>{const r=[...document.querySelectorAll('.pane .tt')].at(-1).getBoundingClientRect();return [r.x+r.width/2,r.y+r.height/2]}")
    (up/'dropped.txt').write_text('d\n'); g.evaluate('a=>window.uiEvent({ev:"drop",paths:[a[0]],x:a[1],y:a[2]})',[str(up/'dropped.txt'),*r])
    until(lambda:sh(f'ls {H_}/dropped.txt {H_}/work/dropped.txt 2>/dev/null').stdout)
    ok('a drop goes to the pane it lands on',pathlib.Path(H_+'/work/dropped.txt').exists() and not pathlib.Path(H_+'/dropped.txt').exists(),sh(f'ls {H_}/dropped.txt {H_}/work/dropped.txt 2>/dev/null').stdout.strip())
'''
exec(compile(HEAD+ADD+BODY+TAIL,'fixes','exec'))
