import pathlib
SRC=(pathlib.Path(__file__).parent/'ui.py').read_text(); HEAD=SRC[:SRC.index("    ok('empty list offers")]; TAIL=SRC[SRC.index("finally:"):]
HEAD=HEAD.replace("sshd(2391);","sshd(2391,extra='MaxStartups 500');")
LIB=r'''
    import statistics,traceback
    def api(cmd,a={}): return g.evaluate("async ([c,a])=>{const m=await import('/api.js');try{return {ok:await m.api(c,a)}}catch(e){return {err:String(e)}}}",[cmd,a])
    def note(*a): print('   FIG',*a,flush=True)
    def H1(i,name,**kw): return dict({'id':i,'name':name,'address':'127.0.0.1','port':'2391','user':'scfree','group':'Lab'},**kw)
    def servers(rows):
        api('save',{'sheet':'Hosts','rows':rows}); g.reload(); g.wait_for_function('window.ui'); time.sleep(.5)
        g.evaluate("()=>{window.tr=[];const u=window.uiEvent;window.uiEvent=e=>{if(e.ev==='transfer')window.tr.push(e);u(e)}}")
    def trust(ms=2500):
        e=time.time()+ms/1000
        while time.time()<e:
            if g.is_visible('#sheet') and 'First time' in g.inner_text('#sheet'): g.click('#sheet #ok'); e=time.time()+1
            time.sleep(.15)
    conn=lambda h: g.evaluate('h=>ui.connect(h).id',h)
    live=lambda: g.evaluate('()=>[...ui.panes.values()].filter(p=>p.live).length')
    panes=lambda: g.evaluate('()=>ui.panes.size')
    def closeall():
        for i in range(400):
            if not panes(): break
            g.evaluate("()=>window.uiEvent({ev:'menu',id:'close'})"); 
            if g.is_visible('#sheet .warn'): g.click('#sheet .warn')
            elif i%20==19: time.sleep(.2)
    def rss():
        try: return int(re.search(r'VmRSS:\s+(\d+)',pathlib.Path(f'/proc/{dev.pid}/status').read_text()).group(1))//1024
        except Exception: return -1
    heap=lambda: g.evaluate('()=>Math.round((performance.memory?.usedJSHeapSize??0)/1048576)')
    sessions=lambda: len(sh("pgrep -f '^sshd: scfre[e]'").stdout.split())
    fds=lambda: len(os.listdir(f'/proc/{dev.pid}/fd'))
    def part(name,fn):
        if os.environ.get('ONLY') and name not in os.environ['ONLY'].split(','): return
        print('   PART',name,flush=True); t=time.time()
        try: fn()
        except Exception as x: ok(name+': ran to the end',False,str(x).split('\n')[0][:300]); traceback.print_exc(limit=3)
        try:
            g.evaluate("()=>{document.getElementById('sheet')?.querySelector('[data-shut]')?.click()}"); g.keyboard.press('Escape'); closeall()
        except Exception as x: note('cleanup',str(x)[:200])
        note(name,f'took {time.time()-t:.0f}s, core {rss()} MB, window heap {heap()} MB, fds {fds()}, sshd {sessions()}, page errors {len(errs)}'); errs and note('errors',errs[:4]); errs.clear()
'''
def run(body,name): exec(compile(HEAD+LIB+body+TAIL,name,'exec'),{'__file__':str(pathlib.Path(__file__))})

# ---- looking at the screen
AUDIT = r'''
    AUDIT="""()=>{const out=[],vw=innerWidth,vh=innerHeight;
      const vis=e=>{const s=getComputedStyle(e),r=e.getBoundingClientRect();if(r.width<1||r.height<1||s.visibility!=='visible')return null;for(let p=e;p;p=p.parentElement){const c=getComputedStyle(p);if(c.display==='none'||+c.opacity<.05)return null}return r};
      const shown=(e,r)=>{let a={l:r.left,t:r.top,r:r.right,b:r.bottom};for(let p=e.parentElement;p;p=p.parentElement){const c=getComputedStyle(p);if(/(auto|scroll|hidden|clip)/.test(c.overflow+c.overflowX+c.overflowY)){const q=p.getBoundingClientRect();a={l:Math.max(a.l,q.left),t:Math.max(a.t,q.top),r:Math.min(a.r,q.right),b:Math.min(a.b,q.bottom)}}}a={l:Math.max(a.l,0),t:Math.max(a.t,0),r:Math.min(a.r,vw),b:Math.min(a.b,vh)};return a.r-a.l>1&&a.b-a.t>1?a:null};
      const name=e=>(e.tagName.toLowerCase()+(e.id?'#'+e.id:'')+(typeof e.className==='string'&&e.className.trim()?'.'+e.className.trim().split(/\\s+/).join('.'):''))+' "'+(e.getAttribute('aria-label')||e.textContent||e.placeholder||'').trim().slice(0,30)+'"';
      const all=[...document.body.querySelectorAll('*')].filter(e=>!e.closest('.xterm,svg'));
      const rgb=s=>{const m=s.match(/[\\d.]+/g);if(!m)return null;let[r,g,b,a=1]=m.map(Number);if(s.startsWith('color(srgb'))[r,g,b]=[r*255,g*255,b*255];return[r,g,b,a]};
      const back=e=>{const L=[];for(let p=e;p;p=p.parentElement){const c=rgb(getComputedStyle(p).backgroundColor);if(c&&c[3]>0){L.push(c);if(c[3]>=1)break}}let base=document.documentElement.dataset.look==='light'?[236,236,240]:[28,28,32];for(const[r,g,b,a]of L.reverse())base=[r*a+base[0]*(1-a),g*a+base[1]*(1-a),b*a+base[2]*(1-a)];return base};
      const lum=c=>{const[r,g,b]=c.map(v=>{v/=255;return v<=.03928?v/12.92:((v+.055)/1.055)**2.4});return .2126*r+.7152*g+.0722*b};
      for(const e of all){const r=vis(e);if(!r)continue;const a=shown(e,r);if(!a)continue;const s=getComputedStyle(e);
        const own=[...e.childNodes].some(n=>n.nodeType===3&&n.textContent.trim());
        if(own&&e.scrollWidth>e.clientWidth+2&&s.overflowX!=='visible'&&s.textOverflow!=='ellipsis'&&!/auto|scroll/.test(s.overflowX))out.push('CUT text without … '+name(e)+' '+e.scrollWidth+'>'+e.clientWidth);
        if(own&&e.scrollHeight>e.clientHeight+3&&/hidden|clip/.test(s.overflowY)&&s.webkitLineClamp==='none')out.push('CUT height '+name(e)+' '+e.scrollHeight+'>'+e.clientHeight);
        if(own&&s.textOverflow==='ellipsis'&&e.scrollWidth>e.clientWidth+1&&e.clientWidth<28)out.push('SQUEEZED to '+e.clientWidth+'px '+name(e));
        if(own&&!e.closest('[disabled],:disabled')){const c=rgb(s.color);if(c&&c[3]>.1){const bg=back(e),f=[0,1,2].map(i=>c[i]*c[3]+bg[i]*(1-c[3])),x=lum(f),y=lum(bg),k=(Math.max(x,y)+.05)/(Math.min(x,y)+.05);if(k<3)out.push('CONTRAST '+k.toFixed(1)+' '+name(e))}}
        if(e.matches('button,input,select,textarea,[role=button],a[href]')&&!e.disabled&&s.pointerEvents!=='none'){
          const x=(a.l+a.r)/2,y=(a.t+a.b)/2,h=document.elementFromPoint(x,y);
          const top=[...document.querySelectorAll('#sheet,#menu,#pop,#dr,#toast,#page')].filter(o=>vis(o));
          if(h&&h!==e&&!e.contains(h)&&!h.contains(e)&&!e.closest('label')?.contains(h)&&!top.some(o=>o.contains(h)&&!o.contains(e))&&!(top.length&&h.id==='shade'))out.push('COVERED '+name(e)+' by '+name(h));
          if((r.right>vw+1||r.left<-1)&&!e.closest('#tabs,#files,#lib,#page,#sheet,#pm,#zone'))out.push('OFF screen '+name(e)+' '+Math.round(r.left)+'..'+Math.round(r.right))}}
      for(const id of ['menu','pop','sheet','dr','toast']){const o=document.getElementById(id);const r=o&&vis(o);if(r&&(r.left<-1||r.top<-1||r.right>vw+1||r.bottom>vh+1))out.push('OUTSIDE window #'+id+' '+[r.left,r.top,r.right,r.bottom].map(Math.round))}
      if(document.documentElement.scrollWidth>vw+1||document.documentElement.scrollHeight>vh+1)out.push('PAGE scrolls '+document.documentElement.scrollWidth+'x'+document.documentElement.scrollHeight);
      return [...new Set(out)]}"""
    seen=set()
    def look_at(label,shot=True):
        time.sleep(.25)
        try: f=g.evaluate(AUDIT)
        except Exception as x: f=['audit failed '+str(x)[:200]]
        new=[x for x in f if x not in seen]; seen.update(new)
        for x in new[:14]: print('   FIND',label,'|',x,flush=True)
        if len(new)>14: print('   FIND',label,'|',len(new)-14,'more like these',flush=True)
        if shot: g.screenshot(path=str(shots/(re.sub(r'[^A-Za-z0-9]+','-',label)+'.png')))
    def size(w,h): g.set_viewport_size({'width':w,'height':h}); time.sleep(.5)
    def settings(**kw):
        cur=g.evaluate('()=>ui.D().Settings'); api('save',{'sheet':'Settings','rows':[x for x in cur if x['id'] not in kw]+[{'id':k,'value':str(v)} for k,v in kw.items()]}); g.reload(); g.wait_for_function('window.ui'); time.sleep(.6)
'''
LIB = LIB + AUDIT
