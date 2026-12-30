// The bridge to the app. In tests the same calls go over a local web socket instead.
import {WIN, slashed} from './win.js';
const T = window.__TAURI__, dec = new TextDecoder(); let onData = () => {}, onEvent = () => {}; export const inApp = !!T;
const frame = b => { const id = new DataView(b).getUint32(0, true), d = new Uint8Array(b, 4); id ? onData(id, d) : onEvent(JSON.parse(dec.decode(d))) };
let call, fast; export const listen = (d, e) => { onData = d; onEvent = e };
// `join` is the number of a terminal when this page is its own window. It then gets that terminal's start instead.
export async function start(join) {
  if (T && join) { const c = new T.core.Channel(); c.onmessage = frame; call = (cmd, a) => T.core.invoke('call', {cmd, a}); fast = (cmd, a) => T.core.invoke('fast', {cmd, a}); T.event.listen('menu', e => onEvent({ev: 'menu', id: e.payload}), {target: T.window.getCurrentWindow().label}); return T.core.invoke('pop_join', {id: join, out: c}) }
  if (T) { const c = new T.core.Channel(); c.onmessage = frame; await T.core.invoke('attach', {out: c}); call = (cmd, a) => T.core.invoke('call', {cmd, a}); fast = (cmd, a) => T.core.invoke('fast', {cmd, a});
    T.event.listen('menu', e => onEvent({ev: 'menu', id: e.payload}), {target: 'main'}); // macOS gives screen points here, so no scaling. Windows gives the screen's own pixels.
    const at = (ev, e) => { const z = WIN ? devicePixelRatio : 1; onEvent({ev, on: true, paths: WIN ? e.payload.paths?.map(slashed) : e.payload.paths, x: e.payload.position.x / z, y: e.payload.position.y / z}) };
    T.event.listen('tauri://drag-enter', e => at('over', e)); T.event.listen('tauri://drag-over', e => at('over', e)); T.event.listen('tauri://drag-leave', () => onEvent({ev: 'over'})); T.event.listen('tauri://drag-drop', e => at('drop', e)); return }
  const ws = new WebSocket('ws://127.0.0.1:' + new URLSearchParams(location.search).get('port')); ws.binaryType = 'arraybuffer'; let n = 0; const wait = new Map(); await new Promise((y, no) => { ws.onopen = y; ws.onerror = no });
  ws.onmessage = m => { if (typeof m.data !== 'string') return frame(m.data); const r = JSON.parse(m.data), [y, no] = wait.get(r.re); wait.delete(r.re); 'error' in r ? no(r.error) : y(r.ok) };
  call = (cmd, a) => new Promise((y, no) => { wait.set(++n, [y, no]); ws.send(JSON.stringify({n, cmd, a})) }); fast = (cmd, a) => ws.send(JSON.stringify({cmd, a})); if (join) return call('pop_join', {id: join}) }
export const api = (cmd, a = {}) => call(cmd, a), quick = (cmd, a) => fast(cmd, a), native = (cmd, a) => T?.core.invoke(cmd, a);
// Choose files to upload with the system's own window.
export const pick = async () => { const f = await native('pick'); return WIN ? f?.map(slashed) : f };
export const updates = !WIN; // the Updates page: the releases hold no Windows build to install yet
