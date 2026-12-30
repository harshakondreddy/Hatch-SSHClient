// One terminal in a window of its own. The main window keeps the connection; this is a second view to type in.
import {api, quick, native, start, listen} from './api.js';
import {attach, BUILT_IN, COLORS} from './highlight.js';
import {smartScroll} from './scroll.js';
import {WIN, winKey} from './win.js';

const $ = x => document.getElementById(x), id = +new URLSearchParams(location.search).get('id');
// What a terminal answers by itself. The main window already does, so this one stays quiet.
const REPLY = /^\x1b(\[[?>]?[\d;]*\$?[Rcnty]$|\[[IO]$|\]|P)/;
let term, seed, marks, early = [];
const close = () => native('pop_close') ?? window.close();
listen((pane, d) => { if (pane !== id) return; term ? term.write(d) : early.push(d) }, e => {
  if (e.ev === 'look' && term) restyle(e.look); else if (e.ev === 'gone') close(); else if (e.ev === 'menu' && e.id === 'close') close(); else if (e.ev === 'menu' && /^(bigger|smaller|normal)$/.test(e.id) && term) size(e.id) });
seed = await start(id).catch(() => null);
if (!seed) close(); else {
  document.title = seed.name; document.documentElement.style.setProperty('--bg', seed.options.theme.background); Object.assign(COLORS, seed.colors);
  // At the old size first, so the history lands as it was. The fit after it keeps the lines in view.
  term = new Terminal({allowProposedApi: true, rightClickSelectsWord: false, scrollback: seed.scrollback, ...seed.options, cols: seed.cols, rows: seed.rows}); const fit = new FitAddon.FitAddon(); term.loadAddon(fit); term.open($('term'));
  marks = attach(term, () => ({on: seed.marks, own: seed.own, builtIn: BUILT_IN.filter(b => seed.rules[b.name]?.on !== false).map(b => ({...b, color: seed.rules[b.name]?.color ?? b.color, back: !!seed.fill})), pop: false}));
  const resize = () => { try { fit.fit() } catch {} }; let told = '';
  const tell = () => { const s = `${term.cols}x${term.rows}`; if (s !== told) { told = s; api('pop_size', {id, cols: term.cols, rows: term.rows}).catch(() => {}) } };
  const send = d => { if (!REPLY.test(d)) quick('pop_input', {id, d}) };
  // The wheel and the mouse go to a full screen program here as they do in the main window.
  smartScroll(term, send, {lines: seed.lines});
  term.write(seed.text, () => { resize(); term.onResize(tell); tell(); term.scrollToBottom() }); early.forEach(d => term.write(d)); early = [];
  addEventListener('resize', resize);
  term.onData(send); term.onBinary(send);
  term.onSelectionChange(() => {}); $('term').addEventListener('mouseup', e => { if (!e.button && seed.copy && term.getSelection()) navigator.clipboard?.writeText(term.getSelection()).catch(() => {}) });
  // Pasting more than one line runs commands, so it is asked first.
  const paste = t => { const clean = (t ?? '').replace(/[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f]/g, ''), n = clean.trim().split(/\r\n?|\n/).length; if (!clean) return;
    if (n < 2 || term.buffer.active.type === 'alternate') return term.paste(clean);
    const q = $('ask'); q.hidden = false; q.querySelector('span').textContent = `Paste ${n} lines into ${seed.name}?`; const done = ok => { q.hidden = true; if (ok) term.paste(clean); term.focus() }; $('yes').onclick = () => done(true); $('no').onclick = () => done(false); $('yes').focus() };
  term.textarea.addEventListener('paste', e => { e.preventDefault(); e.stopImmediatePropagation(); paste(e.clipboardData?.getData('text/plain')) }, true);
  addEventListener('contextmenu', e => { e.preventDefault(); api('clipboard').then(paste, () => {}) });
  // Windows has no menu bar with shortcuts, so the keys are read here.
  if (WIN) term.attachCustomKeyEventHandler(e => { const k = e.type === 'keydown' && winKey(e); if (!k || k === 'paste') return !k; const s = term.getSelection(); if (k === 'copy-some' && !s) return true; e.preventDefault();
    if (k.startsWith('copy')) { if (s) { navigator.clipboard?.writeText(s).catch(() => {}); term.clearSelection() } } else if (k === 'close') close(); else if (/^(bigger|smaller|normal)$/.test(k)) size(k); return false });
  term.focus(); addEventListener('focus', () => term.focus());
  window.popup = {term, paste};
}
function restyle(look) { const z = term.options.fontSize - seed.options.fontSize; Object.assign(seed, look); Object.assign(COLORS, look.colors); document.documentElement.style.setProperty('--bg', look.options.theme.background); for (const k in look.options) term.options[k] = look.options[k]; term.options.fontSize = look.options.fontSize + z; marks.refresh(); dispatchEvent(new Event('resize')) }
function size(k) { term.options.fontSize = k === 'normal' ? seed.options.fontSize : Math.max(8, Math.min(32, term.options.fontSize + (k === 'bigger' ? 1 : -1))); dispatchEvent(new Event('resize')) }
