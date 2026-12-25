// Demo only: opening scene, and the phone layout.
import "./app.js";
const $ = i => document.getElementById(i), phone = matchMedia('(max-width:759px)'), vv = window.visualViewport;
const size = () => { if (vv && phone.matches) { document.documentElement.style.setProperty('--vh', vv.height + 'px'); scrollTo(0, 0) } else document.documentElement.style.removeProperty('--vh') }; vv?.addEventListener('resize', size); size();
let sticky = false; const K = [['Esc', '\x1b'], ['Tab', '\t'], ['Ctrl'], ['↑', '\x1b[A'], ['↓', '\x1b[B'], ['←', '\x1b[D'], ['→', '\x1b[C'], ['^C', '\x03'], ['/', '/'], ['|', '|'], ['-', '-'], [':', ':']], keys = document.createElement('div'); keys.id = 'keys'; document.querySelector('main').append(keys); const draw = () => keys.innerHTML = K.map(([t], i) => `<button data-i="${i}" style="${t === 'Ctrl' && sticky ? 'background:#2470D6;color:#fff' : ''}">${t}</button>`).join(''); draw(); keys.onpointerdown = e => e.preventDefault(); keys.onclick = e => { const k = K[e.target.dataset.i], p = window.ui.active; if (!k || !p) return; if (!k[1]) { sticky = !sticky; return draw() } p.send(k[1]) }; addEventListener('keydown', () => {}, true);
document.addEventListener('beforeinput', e => { if (sticky && e.data?.length === 1 && e.target.matches('.xterm-helper-textarea')) { e.preventDefault(); sticky = false; draw(); window.ui.active.send(String.fromCharCode(e.data.toUpperCase().charCodeAt(0) & 31)) } }, true);
// Fourteen terminals ready to push around: single tabs and two splits.
const C = window.ui.connect, split = (first, ...more) => { let at = C(first).id; for (const h of more) at = C(h, {at, side: 'right'}).id };
C('k8s-master-1', {run: 'kubectl get pods'}); C('k8s-node-1'); C('k8s-node-2', {run: 'df -h'}); C('web-01'); C('web-02', {run: 'ls -la /tmp'}); C('db-01'); C('old-nas'); C('lab-switch'); split('k8s-master-1', 'k8s-node-1', 'k8s-node-2', 'web-01'); split('web-02', 'db-01');
setTimeout(() => document.querySelector('#tabs [data-i="0"]')?.click(), 60);
// What was copied here, for right-click paste when the browser does not let a page read the clipboard.
const write = navigator.clipboard?.writeText?.bind(navigator.clipboard); if (write) try { navigator.clipboard.writeText = t => { window.copied = t; return write(t).catch(() => {}) } } catch {}
addEventListener('copy', () => { window.copied = String(getSelection()) || window.ui.active?.term.getSelection() || window.copied });
