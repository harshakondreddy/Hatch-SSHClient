import pathlib,sys; sys.path.insert(0,str(pathlib.Path(__file__).parent)); from common import run
run(r'''
    servers([H1('a','alpha'),H1('b','beta')]); conn('a'); trust(); until(lambda:live()==1); closeall()
    SCREEN="()=>{const p=ui.tabs()[0],P=[...ui.panes.values()][0],b=P.term.buffer.active,L=[];for(let y=0;y<b.length;y++){const l=b.getLine(y);L.push(l.translateToString(true))}const c=(y,x)=>{const k=b.getLine(y).getCell(x);return [k.getChars(),k.getFgColor(),k.getBgColor(),k.isBold()?1:0]};let red=L.findIndex(s=>s.startsWith('RED '));return {text:L.join('\\n').replace(/\\n+$/,''),n:b.length,x:b.cursorX,y:b.baseY+b.cursorY,view:b.viewportY,red:red<0?null:[c(red,0),c(red,4),c(red,8),c(red,12)],nap:!!P.nap,marks:P.prompts.filter(m=>!m.isDisposed).map(m=>m.line),bp:P.term.modes.bracketedPasteMode}}"
    def fill():
        conn('a'); until(lambda:g.evaluate('()=>ui.active.ready===true'),15000)
        ent("printf 'RED \\033[31;1mone\\033[0m \\033[48;5;27mtwo\\033[0m \\033[38;2;10;200;30mrgb\\033[0m\\n'; seq 1 3000; printf '%0.sW' $(seq 1 700); echo; echo ünïcode 漢字 ✓"); until(lambda:g.evaluate('()=>ui.active.ready===true'),20000); time.sleep(1)
    def sleeping():
        g.evaluate("()=>localStorage.napMs=3000"); g.reload(); g.wait_for_function('window.ui'); time.sleep(.6); fill(); before=g.evaluate(SCREEN)
        conn('b'); ok('the hidden tab goes to sleep',until(lambda:g.evaluate(SCREEN)['nap'],20000)); s=g.evaluate(SCREEN); ok('its history is let go',s['n']<200,str(s['n'])); ok('a paste into it would still be bracketed',s['bp']==before['bp'] and s['bp'],str((s['bp'],before['bp'])))
        ok('the shown tab stays awake',g.evaluate('()=>!ui.active.nap'))
        g.click('#tabs>.tab >> nth=0'); time.sleep(1.2); a=g.evaluate(SCREEN); look_at('woken')
        ok('waking brings back every line',a['text']==before['text'],next((repr((i,before['text'][i-30:i+20],a['text'][i-30:i+20])) for i in range(min(len(a['text']),len(before['text']))) if a['text'][i]!=before['text'][i]),'tail '+repr((before['text'][-60:],a['text'][-60:]))))
        ok('colours and bold come back',a['red']==before['red'],f"{a['red']} vs {before['red']}")
        ok('the cursor is where it was',(a['x'],a['y'])==(before['x'],before['y']),f"{(a['x'],a['y'])} vs {(before['x'],before['y'])}")
        ok('prompt marks come back',a['marks']==before['marks'],f"{a['marks']} vs {before['marks']}")
        ok('paste mode comes back',a['bp']==before['bp'],str((a['bp'],before['bp'])))
        ent('echo still-alive'); ok('and it still works',until(lambda:'\nstill-alive' in g.evaluate(SCREEN)['text'],8000))
    def two(): fill(); conn('b'); until(lambda:live()==2,10000)
    def output():
        two(); ent_a=None; g.click('#tabs>.tab >> nth=0'); ent('sleep 14; echo woke-by-output'); g.click('#tabs>.tab >> nth=1')
        ok('asleep while the command is quiet',until(lambda:g.evaluate(SCREEN)['nap'],10000))
        ok('new output wakes it and lands after the history',until(lambda:(lambda t:'RED ' in t and t.rstrip().split('\n')[-2]=='woke-by-output')(g.evaluate(SCREEN)['text']),20000),repr(g.evaluate(SCREEN)['text'][-200:]))
    def narrower():
        two(); ok('asleep again',until(lambda:g.evaluate(SCREEN)['nap'],20000)); size(760,500); g.click('#tabs>.tab >> nth=0'); time.sleep(1.2); t=g.evaluate(SCREEN)['text'].replace('\n','')
        ok('woken in a narrower window, nothing is lost',('W'*700) in t and '漢字' in t); size(1180,740)
    def full():
        two(); g.click('#tabs>.tab >> nth=0'); ent('seq 1 200; less /etc/services'); time.sleep(1); g.click('#tabs>.tab >> nth=1'); time.sleep(7); ok('a full screen program keeps its tab awake',not g.evaluate(SCREEN)['nap']); g.click('#tabs>.tab >> nth=0'); g.keyboard.press('q'); time.sleep(.5)
    def off():
        closeall(); g.click('#left [data-t=gear]'); g.click('#pn [data-g=look]'); time.sleep(.4); found=None
        for k in ('look','color','data','keys'):
            g.click(f'#pn [data-g={k}]'); time.sleep(.3)
            if g.get_by_text('Sleep tabs you have not looked at').count(): found=k; break
        ok('the setting is on the Settings page',found is not None,str(found)); look_at('setting'); g.click('#pd')
    for n,f in (('sleeping tabs',sleeping),('output wakes',output),('narrower',narrower),('full screen',full),('setting',off)): part(n,f)
    g.evaluate("()=>localStorage.removeItem('napMs')"); b.close()
''','u6')
