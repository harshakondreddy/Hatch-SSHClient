// Split layout. A layout is either a pane {id} or a group {dir:'row'|'col', kids:[...], size:[...]} (sizes add up to 1).
// Every function returns a new layout, so undo and saving are easy.
export const pane = id => ({id});
export const ids = t => !t ? [] : t.kids ? t.kids.flatMap(ids) : [t.id];
const fix = t => { // drop empty groups, unwrap single ones, merge a row inside a row
  if (!t?.kids) return t;
  let k = [], s = [];
  t.kids.forEach((c, i) => { c = fix(c); if (!c) return; if (c.dir === t.dir) c.kids.forEach((g, j) => { k.push(g); s.push(t.size[i] * c.size[j]) }); else { k.push(c); s.push(t.size[i]) } });
  if (!k.length) return null; if (k.length === 1) return k[0];
  const sum = s.reduce((a, b) => a + b); return {dir: t.dir, kids: k, size: s.map(x => x / sum)};
};
const map = (t, f) => t.kids ? {...t, kids: t.kids.map(c => map(c, f))} : f(t);
// Put a new pane beside `at` (left, right, top, bottom). at = null puts it along the whole window edge.
export function add(t, at, side, id) {
  if (!t) return pane(id);
  const dir = side === 'left' || side === 'right' ? 'row' : 'col', first = side === 'left' || side === 'top';
  const n = typeof id === 'object' ? id : pane(id), wrap = (x, r = .5) => ({dir, kids: first ? [n, x] : [x, n], size: first ? [r, 1 - r] : [1 - r, r]});
  return fix(at == null ? wrap(t, 1 / 3) : map(t, p => p.id === at ? wrap(p) : p));
}
export const close = (t, id) => t && fix(map(t, p => p.id === id ? null : p));
export const swap = (t, a, b) => map(t, p => p.id === a ? pane(b) : p.id === b ? pane(a) : p);
export function move(t, id, at, side) { if (id === at) return t; if (side === 'center') return swap(t, id, at); const rest = close(t, id); return rest ? add(rest, at, side, id) : t }
// Equal shares after a pane opens or closes. A part counts as many shares as panes it holds side by side.
const span = (t, dir) => !t.kids ? 1 : t.dir === dir ? t.kids.reduce((a, c) => a + span(c, dir), 0) : Math.max(...t.kids.map(c => span(c, dir)));
export const even = t => { if (!t?.kids) return t; const n = t.kids.map(c => span(c, t.dir)), sum = n.reduce((a, b) => a + b); return {...t, kids: t.kids.map(even), size: n.map(x => x / sum)} };
// Pixel positions. gap = space between panes, which is also the bar you drag.
export function place(t, x, y, w, h, gap = 6, path = [], out = {panes: {}, bars: []}) {
  if (!t) return out; if (!t.kids) { out.panes[t.id] = {x, y, w, h}; return out }
  const row = t.dir === 'row', room = (row ? w : h) - gap * (t.kids.length - 1); let at = row ? x : y;
  t.kids.forEach((c, i) => { const n = room * t.size[i]; row ? place(c, at, y, n, h, gap, [...path, i], out) : place(c, x, at, w, n, gap, [...path, i], out); at += n; if (i < t.kids.length - 1) { out.bars.push({path, i, dir: t.dir, room, x: row ? at : x, y: row ? y : at, w: row ? gap : w, h: row ? h : gap}); at += gap } });
  return out;
}
const edit = (t, path, f) => path.length ? {...t, kids: t.kids.map((c, i) => i === path[0] ? edit(c, path.slice(1), f) : c)} : f(t);
// Smallest size a part needs so that every pane inside stays usable.
const need = (t, dir, min, gap) => !t.kids ? min : t.dir === dir ? t.kids.reduce((a, c) => a + need(c, dir, min, gap), gap * (t.kids.length - 1)) : Math.max(...t.kids.map(c => need(c, dir, min, gap)));
// Drag a bar by px. Only the two parts beside it change. Stops at the smallest usable size.
export const drag = (t, bar, px, min = 120, gap = 6) => edit(t, bar.path, g => { const s = [...g.size], i = bar.i, sum = s[i] + s[i + 1]; let lo = need(g.kids[i], g.dir, min, gap) / bar.room, hi = sum - need(g.kids[i + 1], g.dir, min, gap) / bar.room; if (lo > hi) return g; s[i] = Math.min(hi, Math.max(lo, s[i] + px / bar.room)); s[i + 1] = sum - s[i]; return {...g, size: s} });
export const equal = (t, bar) => edit(t, bar.path, g => ({...g, size: g.kids.map(() => 1 / g.kids.length)}));
// Where would a dragged tab land? Outer quarter of a pane = that side, middle = swap, very edge of the window = full side.
export function target(t, box, px, py, gap = 6) {
  const e = 14; if (px < 0 || py < 0 || px > box.w || py > box.h) return null;
  const edge = px < e ? 'left' : px > box.w - e ? 'right' : py < e ? 'top' : py > box.h - e ? 'bottom' : null;
  if (edge && ids(t).length > 1) { const s = 1 / 3; return {at: null, side: edge, x: edge === 'right' ? box.w * (1 - s) : 0, y: edge === 'bottom' ? box.h * (1 - s) : 0, w: edge === 'left' || edge === 'right' ? box.w * s : box.w, h: edge === 'top' || edge === 'bottom' ? box.h * s : box.h} }
  for (const [id, r] of Object.entries(place(t, 0, 0, box.w, box.h, gap).panes)) { const u = (px - r.x) / r.w, v = (py - r.y) / r.h; if (u < 0 || v < 0 || u > 1 || v > 1) continue;
    const d = {left: u, right: 1 - u, top: v, bottom: 1 - v}; const [side, n] = Object.entries(d).sort((a, b) => a[1] - b[1])[0]; const key = ids(t).find(x => String(x) === id);
    if (n > .3) return {at: key, side: 'center', ...r};
    return {at: key, side, x: side === 'right' ? r.x + r.w / 2 : r.x, y: side === 'bottom' ? r.y + r.h / 2 : r.y, w: side === 'left' || side === 'right' ? r.w / 2 : r.w, h: side === 'top' || side === 'bottom' ? r.h / 2 : r.h} }
  return null;
}
export function valid(t, seen = new Set()) { if (!t) return false; if (!t.kids) { if (seen.has(t.id)) return false; seen.add(t.id); return true } return t.kids.length > 1 && t.kids.length === t.size.length && Math.abs(t.size.reduce((a, b) => a + b, 0) - 1) < 1e-6 && t.size.every(x => x > 0) && t.kids.every(c => c.dir !== t.dir && valid(c, seen)) }
