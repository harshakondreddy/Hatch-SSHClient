// Colors words in terminal output. Built-in rules plus the person's own words.
// Own words ignore capitals unless "Match capitals" is on. Plain text by default; "Pattern" allows a regular expression.
export const COLORS = {red: '#FF8A80', orange: '#FFB454', yellow: '#F2C14E', green: '#5FD38A', cyan: '#67D4E8', blue: '#7DB8FF', purple: '#B7A4F5', pink: '#FF8AC4'};
const words = s => new RegExp(`(?<![\\w-])(?:${s})(?![\\w-])`, 'gi');
export const BUILT_IN = [
  {name: 'Errors', color: 'red', re: words('error|errors|failed|failure|fatal|denied|refused|panic|notready|crashloopbackoff|oomkilled|out of memory|imagepullbackoff|evicted')},
  {name: 'Warnings', color: 'yellow', re: words('warn|warning|pending|timeout|timed out|deprecated|retry|unknown|containercreating|terminating')},
  {name: 'Healthy', color: 'green', re: words('ok|success|succeeded|running|ready|active|enabled|completed|healthy|bound')},
  {name: 'Addresses', color: 'cyan', re: /(?<![\w.])(?:\d{1,3}\.){3}\d{1,3}(?:\/\d{1,2})?(?![\w.])/g},
  {name: 'Paths', color: 'orange', re: /(?<![\w.:/])(?:\/[\w.@+-]+){2,}\/?/g},
  {name: 'Dates', color: 'purple', re: /\b(?:\d{4}-\d\d-\d\d[T ]\d\d:\d\d:\d\d|(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec) [ \d]\d \d\d:\d\d:\d\d)/g}];
export const hexOf = c => COLORS[c] ?? (/^#[0-9a-f]{6}$/i.test(c) ? c : '#8D99A8'), inkOn = c => { const [r, g, b] = [1, 3, 5].map(i => parseInt(hexOf(c).slice(i, i + 2), 16)); return r * .3 + g * .59 + b * .11 > 120 ? '#0E1218' : '#FFFFFF' };
const esc = s => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
// Several words can be typed at once, separated by commas. Returns null for an empty or broken entry.
export function compile(w) { const list = (w.pattern ? [w.text] : w.text.split(',')).map(s => s.trim()).filter(Boolean); if (!list.length) return null;
  try { const src = list.map(s => w.pattern ? s : esc(s)).join('|'), l = w.whole ? '(?<![\\p{L}\\p{N}_])' : '', r = w.whole ? '(?![\\p{L}\\p{N}_])' : ''; const re = new RegExp(`${l}(?:${src})${r}`, w.capitals ? 'gu' : 'giu'); return re.test('') ? null : (re.lastIndex = 0, re) } catch { return null } }
// Own words come first, so they win over built-in colors. Returns [{at, len, color, back}] without overlaps.
export function find(text, own = [], builtIn = BUILT_IN) { const out = [], used = new Uint8Array(text.length + 1); if (text.length > 4000) return out;
  for (const r of [...own.map(w => ({re: w.re ??= compile(w), color: w.color, back: w.style === 'box', own: true})), ...builtIn]) { if (!r.re) continue; let n = 0; r.re.lastIndex = 0; for (const m of text.matchAll(r.re)) { if (!m[0] || ++n > 200) break; let free = true; for (let i = m.index; i < m.index + m[0].length; i++) if (used[i]) { free = false; break } if (!free) continue; used.fill(1, m.index, m.index + m[0].length); out.push({at: m.index, len: m[0].length, color: r.color, back: !!r.back, own: !!r.own}) } }
  return out.sort((a, b) => a.at - b.at) }
const pale = hex => '#' + [1, 3, 5].map(i => Math.round(255 - (255 - parseInt(hex.slice(i, i + 2), 16)) * .2).toString(16).padStart(2, '0')).join('');
// Paints only what is on screen. Text the server already colored keeps its color, except for own words.
export function attach(term, get) { let marks = [], due = 0; const clear = () => { marks.forEach(m => { m[0].dispose(); m[1].dispose() }); marks = [] };
  const paint = () => { due = 0; clear(); const b = term.buffer.active, s = get(); if (b.type !== 'normal' || !s.on) return;
    let y = b.viewportY; const end = Math.min(b.length, y + term.rows); while (y > 0 && y > b.viewportY - 20 && b.getLine(y)?.isWrapped) y--;   // start of a long line
    while (y < end) { let n = 1; while (n < 40 && b.getLine(y + n)?.isWrapped) n++;                                                          // a long line covers several rows
      let t = ''; const at = []; for (let r = 0; r < n; r++) { const l = b.getLine(y + r), s = l.translateToString(false); if (s.length === term.cols && !/[^\x00-\xff]/.test(s)) { for (let x = 0; x < s.length; x++) at.push(r * term.cols + x); t += s } else for (let x = 0; x < term.cols; x++) { const c = l.getCell(x); if (!c || !c.getWidth()) continue; const ch = c.getChars() || ' '; for (let k = 0; k < ch.length; k++) at.push(r * term.cols + x); t += ch } }
      if (t.trim()) for (const h of find(t, s.own, s.builtIn)) { const from = at[h.at], to = at[h.at + h.len - 1] + 1, c = b.getLine(y + Math.floor(from / term.cols)).getCell(from % term.cols); if (!h.own && c && !c.isFgDefault()) continue; const hex = hexOf(h.color);
        for (let p = from; p < to;) { const r = Math.floor(p / term.cols), stop = Math.min(to, (r + 1) * term.cols), row = y + r; if (row >= b.viewportY && row < end) { const m = term.registerMarker(row - b.baseY - b.cursorY); const d = m && term.registerDecoration({marker: m, x: p % term.cols, width: stop - p, layer: 'bottom', ...(h.back ? {backgroundColor: hex, foregroundColor: inkOn(hex)} : s.pop ? {backgroundColor: pale(hex), foregroundColor: hex} : {foregroundColor: hex})}); if (d) marks.push([d, m]); else m?.dispose() } p = stop } }
      y += n } };
  const soon = () => { due ||= requestAnimationFrame(paint) }; const subs = [term.onWriteParsed(soon), term.onScroll(soon), term.onResize(soon), term.buffer.onBufferChange(soon)]; soon(); return {refresh: soon, dispose: () => { clear(); subs.forEach(x => x.dispose()) }} }
