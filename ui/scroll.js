// Scrolling inside Vim, less, tmux and other full-screen programs.
// - The wheel or trackpad scrolls the program itself.
// - Dragging still selects text for copying, even when the program asked for the mouse.
// - Option-click is passed to the program (moves the Vim cursor, picks a tmux pane).
const MOUSE = new Set([9, 1000, 1002, 1003, 1005, 1006, 1015, 1016]), TRACK = [9, 1000, 1002, 1003];
export function smartScroll(term, send, opt = {}) {
  const o = {lines: 3, clicks: 'option', ...opt}, on = new Set(); let rest = 0;
  const flat = p => p.map(x => Array.isArray(x) ? x[0] : x);
  const set = v => p => { p = flat(p); for (const m of p) if (MOUSE.has(m)) v ? on.add(m) : on.delete(m); return o.clicks !== 'program' && p.every(m => MOUSE.has(m)) };
  term.parser.registerCsiHandler({prefix: '?', final: 'h'}, set(true));
  term.parser.registerCsiHandler({prefix: '?', final: 'l'}, set(false));
  term.parser.registerEscHandler({final: 'c'}, () => { on.clear(); return false });   // full reset
  const tracking = () => TRACK.some(m => on.has(m));
  const cell = e => { const r = term.element.querySelector('.xterm-screen').getBoundingClientRect(); const q = (v, n) => Math.min(n, Math.max(1, Math.floor(v) + 1)); return [q((e.clientX - r.left) / (r.width / term.cols), term.cols), q((e.clientY - r.top) / (r.height / term.rows), term.rows), r.height / term.rows] };
  const report = (b, x, y, up) => on.has(1006) ? `\x1b[<${b};${x};${y}${up ? 'm' : 'M'}` : up || x > 223 || y > 223 ? '' : '\x1b[M' + String.fromCharCode(32 + b, 32 + x, 32 + y);
  term.attachCustomWheelEventHandler(e => {
    const alt = term.buffer.active.type === 'alternate'; if (!tracking() && !alt || e.shiftKey && !alt) return true;   // normal scrollback
    const [x, y, ch] = cell(e); let n = e.deltaMode === 1 ? e.deltaY : e.deltaMode === 2 ? e.deltaY * term.rows : e.deltaY / ch;
    if (rest * n < 0) rest = 0; rest += n; const step = o.lines, k = Math.trunc(rest / step); if (!k) return false; rest -= k * step;
    const c = Math.min(Math.abs(k), 20);
    if (tracking()) send(report(k < 0 ? 64 : 65, x, y).repeat(c)); else if (o.page?.()) send((k < 0 ? '\x19' : '\x05').repeat(c * step)); else send(((term.modes.applicationCursorKeysMode ? '\x1bO' : '\x1b[') + (k < 0 ? 'A' : 'B')).repeat(c * step));
    return false;
  });
  term.element.addEventListener('mousedown', e => { if (!e.altKey || e.button || !tracking() || o.clicks !== 'option') return; const [x, y] = cell(e); send(report(0, x, y) + report(0, x, y, true)); e.preventDefault(); e.stopPropagation() }, true);
  return {tracking, options: o, on};
}
