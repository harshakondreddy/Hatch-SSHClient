# Builds the browser demo from the real interface in ../ui. Run: python3 demo/build.py. The result is in demo/site.
import os, shutil
H=os.path.dirname(os.path.abspath(__file__)); U=H+'/../ui/'; L=H+'/site/'; os.makedirs(L,exist_ok=True)
for f in('api.js','session.js','sim.js','extra.js'): shutil.copy(H+'/'+f,L+f)
for f in('app.js','layout.js','scroll.js','highlight.js','editor.js'): shutil.copy(U+f,L+f)
h=open(U+'index.html').read()
def q(o,n):
    global h
    assert o in h,o[:60]; h=h.replace(o,n,1)
q('<link rel="icon" href="data:,"><title>Hatch</title>\n<link rel="stylesheet" href="vendor/xterm.css">','<title>Hatch, try it</title>\n<meta name="claude:search" content="A clickable, typeable preview of a compact Mac SSH client. Type commands in a real terminal against made-up servers, become root, use jump hosts, split panes, upload and download files, highlight your own words, and change everything in one Settings page.">\n<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/@xterm/xterm@6.0.0/css/xterm.css">')
q('body{margin:0;background:transparent','body{margin:0;background:var(--wall) fixed')
D='https://cdn.jsdelivr.net/npm/@xterm/'
for a,b in(('xterm.js',D+'xterm@6.0.0/lib/xterm.js'),('addon-fit.js',D+'addon-fit@0.11.0/lib/addon-fit.js'),('addon-search.js',D+'addon-search@0.16.0/lib/addon-search.js')): q('vendor/'+a,b)
q('<script type="module" src="app.js"></script>','<script type="module">import "./extra.js";</script>')
q('</head>','''<style>
.lights{position:fixed;z-index:16;left:15px;top:13px;display:flex;gap:8px;pointer-events:none}.lights i{width:12px;height:12px;border-radius:6px}#show2,#keys{display:none}
@media(max-width:759px){.lights{display:none}:root{--frow:36px!important;--fs:14px}input,select,textarea{font-size:16px!important}
#tb{height:auto!important;flex-wrap:wrap;padding-left:0!important;gap:6px!important}#lcap .ib{width:36px!important;height:32px!important}#addh{width:32px!important;height:36px!important}#dr{display:none!important}.sx{grid-template-columns:minmax(0,1fr)!important;grid-template-rows:minmax(0,1fr) auto minmax(0,1fr)}.mid{flex-direction:row}.sp .file{height:36px!important;touch-action:pan-y!important;grid-template-columns:18px minmax(0,1fr) 58px!important}.sp .file small:last-child,.cols2 button:last-child{display:none!important}.cols2{grid-template-columns:minmax(0,1fr) 62px!important}.tools .hunt{display:none!important}.choose .big{display:none}.choose{padding-top:12px!important}.xr{grid-template-columns:18px minmax(0,1fr) 90px!important}.xr small{display:none}#tabs{flex:1 1 calc(100% - 200px)!important}#tabs .tab,.cap{height:36px!important;border-radius:18px!important}.nm{height:32px!important}.nm button,.tab button{width:26px!important;height:28px!important;opacity:.8!important}.gapx{display:none}#tools{order:8}#tools .ib{width:36px!important;height:32px!important}#rb{order:9;height:34px!important;line-height:34px!important;margin-left:auto}#st{display:none!important}
#keys{display:flex!important;flex:none;gap:4px;overflow-x:auto;scrollbar-width:none}#fp{position:absolute!important;inset:0!important;width:auto!important;z-index:9!important;background:var(--panel)!important}#mid{position:relative}#fg{display:none}#fbar .ib{width:36px!important;height:34px!important}#pi{height:34px}#fhead .ib,#path .ib{width:34px!important;height:32px!important}#path{height:34px}
.btn{min-height:36px;border-radius:18px}#menu button{min-height:40px}.pg{height:32px!important;padding:0 9px!important}.pg svg{display:none}.gridv .srv{height:46px!important}.listv .srv{height:38px!important}.listv .srv b{flex-basis:42%!important}.srvs .srv .btn{width:36px!important;height:30px!important}#lb{padding:10px 12px 20px!important}#lb header{flex-wrap:wrap}#lb header h2{flex:1 1 100%!important}.hunt{flex:1;height:34px}
#page{grid-template-columns:minmax(0,1fr)!important;grid-template-rows:auto minmax(0,1fr)}#page nav{padding:5px}#page nav h2,#page nav .top{display:none}#page nav #pd{margin:0 0 6px}#pn{display:flex;overflow-x:auto;scrollbar-width:none}#pn button{width:auto!important;flex:none;height:36px;white-space:nowrap}#pg{padding:4px 8px 20px!important}#pm header{padding:8px!important}.line{flex-wrap:wrap}.line .field:not([type=number]){width:100%!important}.line .seg{flex:1}.form>div,.box>div,.form details>div,.two2,.pair{grid-template-columns:minmax(0,1fr)!important}#shade{padding-top:4vh!important}}
</style></head>''')
q('<div id="app">','<div class="lights" aria-hidden="true"><i style="background:#FF5F57"></i><i style="background:#FEBC2E"></i><i style="background:#28C840"></i></div><div id="app">')
open(L+'index.html','w').write(h)
