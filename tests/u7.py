import pathlib,sys; sys.path.insert(0,str(pathlib.Path(__file__).parent)); from common import run
run(r'''
    servers([H1('a','alpha')]); conn('a'); trust(); until(lambda:live()==1); closeall()
    R=pathlib.Path('/home/scfree/res'); sh(f'rm -rf {R}; mkdir -p {R}; chown scfree: {R}')
    def make(p,mb): sh(f'head -c {mb*1000000} /dev/urandom > {p}')
    md5=lambda p: sh(f'md5sum < {p}').stdout.split()[0] if pathlib.Path(p).exists() else None
    size_=lambda pat: max([x.stat().st_size for x in pat[0].glob(pat[1])] or [0])
    cut=lambda: sh('pkill -KILL -u scfree')
    def open_sftp():
        if not g.is_visible('#lib'): g.click('#srv')
        g.click('#lb [data-l=sftp]'); time.sleep(.6)
        if g.locator('#sR [data-pick=a]').count(): g.locator('#sR [data-pick=a]').click(); trust()
        until(lambda:g.locator('#sR .file').count()>0,15000)
        if not g.locator('#sR .file[data-f="res"]').count(): return
        g.locator('#sR .file[data-f=res]').dblclick(); time.sleep(.8)
    def pull(a,b):
        a.wait_for(); b.wait_for(); time.sleep(.5); r=a.bounding_box(); q=b.bounding_box(); g.mouse.move(r['x']+30,r['y']+r['height']/2); g.mouse.down(); g.mouse.move(q['x']+q['width']/2,q['y']+q['height']/2,steps=10); time.sleep(.3); g.mouse.up()
    reload_=lambda: [g.click(f'{s} [data-b=ref]') for s in ('#sL','#sR')]
    resume=lambda: g.locator('#xf [data-again]').first
    make(home/'big.bin',900); make(home/'first.bin',1)
    def upload():
        open_sftp(); reload_(); time.sleep(1)
        pull(g.locator('#sL .file[data-f="big.bin"]'),g.locator('#sR .ls'))
        ok('upload runs',until(lambda:size_((R,'big.bin.*.part'))>30_000000,20000)); cut()
        ok('a cut upload offers Resume',until(lambda:resume().count()==1,30000),g.inner_text('#xf').replace(chr(10),' | ')[:240]); look_at('resume-row')
        kept=size_((R,'big.bin.*.part')); ok('the half is kept',0<kept<900_000000,str(kept))
        g.evaluate("()=>{window.seen=[];const x=document.getElementById('xf');new MutationObserver(()=>{const u=x.querySelector('u.run');u&&seen.push(parseFloat(u.style.getPropertyValue('--v')))}).observe(x,{childList:true,subtree:true})}")
        resume().click(); ok('resume finishes the upload',until(lambda:(R/'big.bin').exists(),90000),g.inner_text('#xf').replace(chr(10),' | ')[:240])
        ok('the file is the same',md5(R/'big.bin')==md5(home/'big.bin'))
        first=next((v for v in g.evaluate('seen') if v>0),0); ok('it carried on, not from the start',first>=100*kept/900_000000-2,f'{first}% after {100*kept/900_000000:.0f}%')
        ok('no half file is left',size_((R,'*.part'))==0)
    def download():
        open_sftp(); sh(f'mv {R}/big.bin {R}/down.bin'); g.click('#lb [data-l=servers]'); open_sftp(); reload_(); time.sleep(1)
        note('buttons',g.evaluate("()=>[...document.querySelectorAll('#sR [data-b]')].map(b=>b.dataset.b).join()"))
        pull(g.locator('#sR .file[data-f="down.bin"]'),g.locator('#sL .file[data-f="first.bin"]'))
        ok('download runs',until(lambda:size_((home,'down.bin.*.part'))>30_000000,20000)); cut()
        ok('a cut download offers Resume',until(lambda:resume().count()==1,30000),g.inner_text('#xf').replace(chr(10),' | ')[:240]); kept=size_((home,'down.bin.*.part')); ok('the local half is kept',0<kept<900_000000,str(kept))
        resume().click(); ok('resume finishes the download',until(lambda:(home/'down.bin').exists(),90000),g.inner_text('#xf').replace(chr(10),' | ')[:240]); ok('the file is the same ',md5(home/'down.bin')==md5(R/'down.bin')); ok('no local half is left',size_((home,'*.part'))==0 and not (home/'down 2.bin').exists())
    def changed():
        make(home/'chg.bin',900); open_sftp(); reload_(); time.sleep(1); g.click('#xf [data-clear]') if g.locator('#xf [data-clear]').is_visible() else None
        pull(g.locator('#sL .file[data-f="chg.bin"]'),g.locator('#sR .ls')); until(lambda:size_((R,'chg.bin.*.part'))>30_000000,20000); cut(); until(lambda:resume().count()==1,30000)
        make(home/'chg.bin',60); resume().click(); ok('a file that changed starts again and arrives right',until(lambda:(R/'chg.bin').exists(),60000) and md5(R/'chg.bin')==md5(home/'chg.bin'))
    def folder():
        d=home/'fold'; d.mkdir(exist_ok=True); make(d/'a.bin',5); make(d/'b.bin',900); open_sftp(); reload_(); time.sleep(1)
        pull(g.locator('#sL .file[data-f="fold"]'),g.locator('#sR .ls')); ok('folder runs',until(lambda:size_((R/'fold','b.bin.*.part'))>30_000000,20000)); at=(R/'fold/a.bin').stat().st_mtime_ns if (R/'fold/a.bin').exists() else 0; cut(); until(lambda:resume().count()==1,30000)
        time.sleep(1.2); resume().click(); ok('a cut folder resumes',until(lambda:(R/'fold/b.bin').exists(),90000),g.inner_text('#xf').replace(chr(10),' | ')[:240]); until(lambda:g.locator('#xf i.run, #xf i.wait').count()==0,90000); ok('both files are right',md5(R/'fold/a.bin')==md5(d/'a.bin') and md5(R/'fold/b.bin')==md5(d/'b.bin'),sh(f'ls -l {R}/fold').stdout.replace(chr(10),' | ')+g.inner_text('#xf').replace(chr(10),' | ')[:200])
        if at: ok('the finished file was not sent again',(R/'fold/a.bin').stat().st_mtime_ns==at)
    def dismiss():
        make(home/'gone.bin',900); open_sftp(); reload_(); time.sleep(1); g.click('#xf [data-clear]') if g.locator('#xf [data-clear]').is_visible() else None
        pull(g.locator('#sL .file[data-f="gone.bin"]'),g.locator('#sR .ls')); until(lambda:size_((R,'gone.bin.*.part'))>30_000000,20000); g.locator('#xf [data-stop]').first.click()
        ok('stopping by hand leaves nothing and no Resume',until(lambda:size_((R,'gone.bin.*.part'))==0,20000) and resume().count()==0 and not (R/'gone.bin').exists())
        pull(g.locator('#sL .file[data-f="gone.bin"]'),g.locator('#sR .ls')); until(lambda:size_((R,'gone.bin.*.part'))>30_000000,20000); cut(); until(lambda:resume().count()==1,30000)
        g.click('#lb [data-l=servers]'); time.sleep(.8); ok('the corner box keeps the cut transfer',g.locator('#tf [data-again]:visible').count()==1,str(g.evaluate("()=>[document.getElementById('tf').hidden,document.getElementById('tf').innerText.replaceAll(String.fromCharCode(10),' | '),document.getElementById('tf').parentElement.id]"))); look_at('corner')
        g.locator('#tf [data-stop]').first.click(); ok('its x forgets it',g.locator('#tf .tr').count()==0); open_sftp(); time.sleep(1); g.click('#sR [data-b=ref]') if g.locator('#sR [data-b=ref]').count() else g.locator('#sR [data-b=again]').click(); time.sleep(2); g.click('#sR [data-b=again]') if g.locator('#sR [data-b=again]').count() else None; ok('and the half goes when the server is read again',until(lambda:size_((R,'gone.bin.*.part'))==0,20000),g.inner_text('#sR').replace(chr(10),' | ')[:200]+' // '+sh(f'ls {R}').stdout.replace(chr(10),' '))
    for n,f in (('upload',upload),('download',download),('changed source',changed),('folder',folder),('stop and dismiss',dismiss)): part(n,f)
    b.close()
''','u7')
