// The bridge to the app. In tests the same calls go over a local web socket instead.
const T = window.__TAURI__, dec = new TextDecoder(); let onData = () => {}, onEvent = () => {}; export const inApp = !!T;
const frame = b => { const id = new DataView(b).getUint32(0, true), d = new Uint8Array(b, 4); id ? onData(id, d) : onEvent(JSON.parse(dec.decode(d))) };
let call, fast; export const listen = (d, e) => { onData = d; onEvent = e };
export async function start() {
  if (T) { const c = new T.core.Channel(); c.onmessage = frame; await T.core.invoke('attach', {out: c}); call = (cmd, a) => T.core.invoke('call', {cmd, a}); fast = (cmd, a) => T.core.invoke('fast', {cmd, a});
    T.event.listen('menu', e => onEvent({ev: 'menu', id: e.payload})); T.event.listen('tauri://drag-enter', () => onEvent({ev: 'over', on: true})); T.event.listen('tauri://drag-leave', () => onEvent({ev: 'over'})); T.event.listen('tauri://drag-drop', e => onEvent({ev: 'drop', paths: e.payload.paths, x: e.payload.position.x / devicePixelRatio, y: e.payload.position.y / devicePixelRatio})); return }
  const ws = new WebSocket('ws://127.0.0.1:' + new URLSearchParams(location.search).get('port')); ws.binaryType = 'arraybuffer'; let n = 0; const wait = new Map(); await new Promise((y, no) => { ws.onopen = y; ws.onerror = no });
  ws.onmessage = m => { if (typeof m.data !== 'string') return frame(m.data); const r = JSON.parse(m.data), [y, no] = wait.get(r.re); wait.delete(r.re); 'error' in r ? no(r.error) : y(r.ok) };
  call = (cmd, a) => new Promise((y, no) => { wait.set(++n, [y, no]); ws.send(JSON.stringify({n, cmd, a})) }); fast = (cmd, a) => ws.send(JSON.stringify({cmd, a})) }
export const api = (cmd, a = {}) => call(cmd, a), quick = (cmd, a) => fast(cmd, a), native = (cmd, a) => T?.core.invoke(cmd, a);
// Choose files to upload with the Mac's own window.
export const pick = () => native('pick');
