// A tab out of sight for a while sleeps: its history is kept as plain text with colours, and the terminal lets go of
// the memory the same lines took. The connection stays open. Looking at the tab, or new output, brings it back.
const BASIC = (n, base) => n < 8 ? base + n : n < 16 ? base + 60 + n - 8 : `${base + 8};5;${n}`;
const colour = (c, k) => { const fg = k === 'Fg', base = fg ? 30 : 40; return c[`is${k}Default`]() ? '' : c[`is${k}RGB`]() ? `${base + 8};2;${c[`get${k}Color`]() >> 16 & 255};${c[`get${k}Color`]() >> 8 & 255};${c[`get${k}Color`]() & 255}` : String(BASIC(c[`get${k}Color`](), base)) };
const style = c => [c.isBold() && 1, c.isDim() && 2, c.isItalic() && 3, c.isUnderline() && 4, c.isBlink() && 5, c.isInverse() && 7, c.isInvisible() && 8, c.isStrikethrough() && 9, colour(c, 'Fg'), colour(c, 'Bg')].filter(Boolean).join(';');

/** The whole buffer as text that draws the same thing again. Wrapped lines are joined, so it fits any width. */
export function picture(term, b = term.buffer.active) {
  const cell = b.getNullCell(), lines = []; let out = '', was = '';
  for (let y = 0; y < b.length; y++) {
    const line = b.getLine(y), wraps = b.getLine(y + 1)?.isWrapped; let end = line.length;
    if (!wraps) while (end > 0) { const c = line.getCell(end - 1, cell); if (c.getChars() || !c.isBgDefault() || c.isInverse() || c.isUnderline()) break; end-- }
    for (let x = 0; x < end; x++) { const c = line.getCell(x, cell); if (!c.getWidth()) continue; const s = style(c); if (s !== was) { out += `\x1b[0;${s}m`; was = s } out += c.getChars() || ' ' }
    if (!wraps && y < b.length - 1) { if (was) { out += '\x1b[0m'; was = '' } out += '\r\n' }
    // Joined at the end: text built up a letter at a time takes many times the memory.
    lines.push(out); out = '';
  }
  return lines.join('') + '\x1b[0m';
}
// What a program switched on and a reset switches off again.
const MOUSE = {x10: 9, vt200: 1000, drag: 1002, any: 1003};
const modes = (t, m = t.modes) => [MOUSE[m.mouseTrackingMode] && `\x1b[?${MOUSE[m.mouseTrackingMode]}h`, /SGR/.test(t._core?.coreMouseService?.activeEncoding) && '\x1b[?1006h', t._core?.coreService?.isCursorHidden && '\x1b[?25l', m.applicationCursorKeysMode && '\x1b[?1h', m.applicationKeypadMode && '\x1b=', m.bracketedPasteMode && '\x1b[?2004h', m.sendFocusMode && '\x1b[?1004h', m.reverseWraparoundMode && '\x1b[?45h', m.wraparoundMode === false && '\x1b[?7l', m.insertMode && '\x1b[4h'].filter(Boolean).join('');

// From the end of the text back up to where the cursor was.
const back = b => { const below = b.length - 1 - (b.baseY + b.cursorY), x = b.cursorX; return (below > 0 ? `\x1b[${below}A` : '') + '\r' + (x ? `\x1b[${x}C` : '') };
/** The history, then the cursor back where it was and what programs had switched on. A full-screen program's screen
 *  goes on top of the history, which is there again when it ends. */
export function whole(t, text) {
  const b = t.buffer.active, n = t.buffer.normal;
  return (b.type === 'alternate' ? picture(t, n) + back(n) + '\x1b[?1049h\x1b[H' : '') + (text ?? picture(t)) + back(b) + modes(t);
}
/** Puts a pane to sleep, unless something on its screen would not survive it. */
export function nap(p, line) {
  const t = p.term, b = t.buffer.active;
  if (p.nap || !p.live || p.held || p.vim || b.type !== 'normal' || t.hasSelection() || t.modes.mouseTrackingMode !== 'none' || b.length <= t.rows) return false;
  for (let y = b.baseY + b.cursorY + 1; y < b.length; y++) if (b.getLine(y).translateToString(true)) return false;
  // A colour still being printed or a scrolling region would not come back.
  const now = t._core?._inputHandler?._curAttrData, own = t._core?._bufferService?.buffer;
  if (now?.fg || now?.bg || own && (own.scrollTop !== 0 || own.scrollBottom !== t.rows - 1)) return false;
  const text = picture(t), on = modes(t);
  p.nap = {all: whole(t, text), text, last: line, up: b.baseY - b.viewportY, marks: p.prompts.filter(m => !m.isDisposed && m.line >= 0).map(m => m.line - (b.baseY + b.cursorY))};
  p.prompts.length = 0; t.reset(); t.write(on); /* a paste must still be bracketed */ return true;
}
export function wake(p) {
  const n = p?.nap; if (!n) return; p.nap = null; const t = p.term;
  t.write(n.all, () => { for (const up of n.marks) { const m = t.registerMarker(up); m && p.prompts.push(m) } n.up > 0 && t.scrollLines(-n.up) });
}
