# Every screen at several window sizes: nothing off the window, nothing on top of something else, no text cut
# without an ellipsis, and terminals that fill their pane. Needs what ui.py needs.
import pathlib
SRC=(pathlib.Path(__file__).parent/'ui.py').read_text(); HEAD=SRC[:SRC.index("    ok('empty list offers")]; TAIL=SRC[SRC.index("finally:"):]
BODY=r'''
    SIZES=[(640,400),(900,600),(1180,740),(1920,1080)]; found={}
    CHECK=r"""()=>{const W=innerWidth,H=innerHeight,out=[];
      const seen=e=>{if(!e.getClientRects().length)return false;for(let n=e;n&&n!==document.body;n=n.parentElement){const s=getComputedStyle(n);if(s.visibility==='hidden'||s.display==='none'||+s.opacity===0)return false}return true};
      const scrolls=e=>{for(let n=e.parentElement;n&&n!==document.body;n=n.parentElement){const s=getComputedStyle(n);if(/auto|scroll/.test(s.overflowX+s.overflowY))return n}return null};
      const name=e=>e.tagName.toLowerCase()+(e.id?'#'+e.id:'')+(typeof e.className==='string'&&e.className?'.'+e.className.trim().split(/\s+/).join('.'):'')+' "'+(e.innerText||e.getAttribute('aria-label')||'').trim().slice(0,30)+'"';
      const top=document.getElementById('shade').style.display==='grid'?document.getElementById('shade'):!document.getElementById('page').hidden?document.getElementById('page'):null;
      const root=top||document.getElementById('app')||document.body;
      for(const e of root.querySelectorAll('button,input,select,textarea,h2,h4,label,b,span,small,code')){ if(!seen(e)||e.closest('.xterm,#dr:not(.open),[hidden]'))continue; const r=e.getBoundingClientRect(); if(!r.width)continue;
        const s=scrolls(e); if(!s&&(r.right>W+1||r.left<-1||r.bottom>H+1||r.top<-1))out.push('off the window: '+name(e));
        const cs=getComputedStyle(e); if(e.clientWidth&&e.scrollWidth>e.clientWidth+1&&cs.overflowX!=='visible'&&cs.textOverflow!=='ellipsis'&&!/INPUT|TEXTAREA|SELECT/.test(e.tagName))out.push('text cut: '+name(e));
        if(e.tagName==='BUTTON'&&e.scrollWidth>e.clientWidth+2&&cs.overflowX==='visible'&&e.innerText.trim())out.push('text spills out: '+name(e)) }
      if(!top){const bar=[...document.querySelectorAll('#lcap button,#tabs,#more,#addh,#st,#tools button')].filter(seen).map(e=>[e,e.getBoundingClientRect()]).filter(x=>x[1].width);
        for(let i=0;i<bar.length;i++)for(let j=i+1;j<bar.length;j++){const a=bar[i][1],b=bar[j][1]; if(Math.min(a.right,b.right)-Math.max(a.left,b.left)>2&&Math.min(a.bottom,b.bottom)-Math.max(a.top,b.top)>2)out.push('overlap: '+name(bar[i][0])+' and '+name(bar[j][0]))}
        if(document.getElementById('lib').hidden)for(const p of document.querySelectorAll('.pane')){if(!seen(p))continue; const t=p.querySelector('.tt').getBoundingClientRect(),s=p.querySelector('.xterm-screen')?.getBoundingClientRect(); if(!s)continue;
          if(s.right>t.right+2||s.bottom>t.bottom+2)out.push('terminal bigger than its pane '+Math.round(s.right-t.right)+','+Math.round(s.bottom-t.bottom)); else if(t.width-s.width>30||t.height-s.height>34)out.push('terminal does not fill its pane '+Math.round(t.width-s.width)+','+Math.round(t.height-s.height))}}
      const g=document.querySelector('#tabs>.grp'); if(!top&&g&&seen(g)){const a=g.getBoundingClientRect(),t=document.getElementById('tabs').getBoundingClientRect(); if(a.left<t.left-1||a.right>t.right+1)out.push('split tab cut off'); if(g.querySelector('.nm.on')&&a.width<90)out.push('split tab squashed')}
      const m=document.getElementById('more'); if(!top&&seen(m)&&/^1 /.test(m.innerText))out.push('tab count shown for one tab');
      const sh=document.getElementById('sheet'); if(top&&top.id==='shade'&&sh.scrollTop>0)out.push('dialog opens scrolled past its title');
      return [...new Set(out)].slice(0,8)}"""
    def look(label,shot=True):
        time.sleep(.45)
        for x in g.evaluate(CHECK): found.setdefault(x,[]).append(label)
        if shot: g.screenshot(path=str(shots/(label+'.png')))
    def every(tag):
        for w,h in SIZES: g.set_viewport_size({'width':w,'height':h}); look(f'{tag}-{w}')
        g.set_viewport_size({'width':1180,'height':740}); time.sleep(.3)
    def closeall():
        while g.locator('.tab [data-x],.nm [data-c]').count():
            g.locator('.tab [data-x]:visible,.nm [data-c]:visible').first.click(force=True); time.sleep(.15); g.is_visible('#sheet .warn') and g.click('#sheet .warn')
    live=lambda n: until(lambda:g.evaluate('()=>[...ui.panes.values()].filter(p=>p.live).length')>=n,15000)
    def add(name,group):
        srv(); g.click('#ns'); g.fill('#hn',name); g.fill('#ha','scfree@127.0.0.1:2391'); g.fill('#hg',group); g.click('#sheet #ok'); until(lambda:name in g.inner_text('#sl'))
    for i in range(12): add(f'web-{i+1:02d}',['Kubernetes','Production','Lab'][i%3])
    add('a-very-long-server-name-in-the-payments-cluster-eu-west-01','A group with a long name too')
    srv(); every('servers'); g.click('#ns'); every('form'); g.keyboard.press('Escape'); srv(); g.click('#df0'); every('defaults'); g.keyboard.press('Escape')
    g.set_viewport_size({'width':740,'height':450}); srow('web-01').dblclick(); until(lambda:g.is_visible('#ok') and 'First time' in g.inner_text('#sheet'),6000) and g.click('#ok'); live(1); figs="()=>[...document.querySelectorAll('#st i:not(.far)')].filter(e=>e.getBoundingClientRect().width>0).length"; ok('figures stay at 740 wide with one tab',until(lambda:g.evaluate(figs)==3,9000),str(g.evaluate(figs))); closeall(); g.set_viewport_size({'width':1180,'height':740}); srv()
    for k in ('sftp','logins','tunnel','snip'): srv(k); every(k)
    srv()
    g.click('#left [data-t=gear]')
    for k in ('look','color','data','keys'): g.click(f'#pn [data-g={k}]'); every('set-'+k)
    g.click('#pd')
    srow('web-01').dblclick(); until(lambda:g.is_visible('#ok') and 'First time' in g.inner_text('#sheet'),6000) and g.click('#ok'); live(1); see('scfree@')
    every('one')
    ent('clear; seq 1 40'); see('40'); g.evaluate("()=>ui.active.find()"); g.keyboard.type('1'); ok('find counts its matches',until(lambda:' of ' in g.inner_text('.pane.on .fb small')),g.inner_text('.pane.on .fb')); every('find'); ok('find floats at the top right',g.evaluate("()=>{const p=document.querySelector('.pane.on').getBoundingClientRect(),f=document.querySelector('.pane.on .fb').getBoundingClientRect();return f.width<p.width*.7&&p.right-f.right<20&&f.top-p.top<12}")); g.click('.pane.on .fb [data-n="0"]')
    files(); every('files'); g.dblclick('#files [data-f="note.txt"]'); until(lambda:g.is_visible('#tx')); every('editor'); g.click('#cl'); files(False)
    g.click('[data-t=right]'); live(2); every('split2'); g.click('[data-t=down]'); live(3); g.click('.pane >> nth=0'); g.click('[data-t=down]'); live(4); every('split4'); files(); every('split4-files'); files(False)
    for i in range(4): g.click(f'.pane >> nth={i}'); g.click('[data-t=right]'); live(5+i)
    every('split8'); files(True); g.set_viewport_size({'width':640,'height':400}); time.sleep(.5); shown="()=>[...document.querySelectorAll('.pane')].filter(e=>e.offsetParent).length"; ok('panes too small to read give way to the current one',g.evaluate(shown)==1,str(g.evaluate(shown))); g.click('#tabs>.grp .gi'); ok('the count lists every pane',g.locator('#menu button').count()==8); was=g.evaluate('()=>ui.active.name'); g.locator('#menu button').nth(2).click(); time.sleep(.3); ok('and picking one shows it',g.evaluate('()=>ui.active.name')!=was and g.evaluate(shown)==1); g.set_viewport_size({'width':1180,'height':740}); files(False); time.sleep(.5); ok('they all return in a bigger window',g.evaluate(shown)==8,str(g.evaluate(shown))); closeall()
    for i in range(8): srv(); srow(f'web-{i+1:02d}').dblclick(); live(i+1)
    every('tabs8')
    for i in range(11): g.click('#left [data-t=mac]'); time.sleep(.15)
    srv(); srow('a-very-long-server-name-in-the-payments-cluster-eu-west-01').dblclick(); live(20); every('tabs20'); files(); g.click('[data-t=right]'); live(21); every('tabs20-split-files')
    g.set_viewport_size({'width':640,'height':400}); g.hover('#srv'); look('hover-640'); g.mouse.move(500,380); time.sleep(.5); g.keyboard.press('Control+k'); look('palette-640'); g.keyboard.press('Escape'); g.locator('.tab').last.click(button='right'); look('menu-640'); g.keyboard.press('Escape')
    # shrink and grow again: the terminals refill
    for w,h in [(640,400),(1920,1080),(640,400),(1180,740)]: g.set_viewport_size({'width':w,'height':h}); time.sleep(.12)
    look('after-resizing'); files(False); closeall()
    for x,at in sorted(found.items()): print('   ISSUE',x,' @',', '.join(at[:5]),'+%d'%(len(at)-5) if len(at)>5 else '',flush=True)
    ok('every screen lays out at every size',not found,f'{len(found)} kinds of problem')
    from PIL import Image,ImageDraw
    for w,_ in SIZES:
        L=sorted(shots.glob(f'*-{w}.png'))
        for n in range(0,len(L),9):
            sheet=Image.new('RGB',(1500,3*330),'#f0f'); d=ImageDraw.Draw(sheet)
            for k,f in enumerate(L[n:n+9]):
                im=Image.open(f); im.thumbnail((496,310)); x,y=(k%3)*502,(k//3)*330; sheet.paste(im,(x,y+16)); d.rectangle([x,y,x+496,y+15],fill='#000'); d.text((x+4,y+3),f.stem,fill='#fff')
            sheet.save(shots/f'sheet-{w}-{n//9}.png')
'''
exec(compile(HEAD+BODY+TAIL,'layout','exec'))
