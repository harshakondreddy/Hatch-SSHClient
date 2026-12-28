// Colors, line numbers and Find for the file editor. The text stays in a plain textarea; a layer
// behind it draws only the lines on screen, so a file at the 2 MB limit stays quick.
import {find as words} from './highlight.js';
const esc = s => s.replace(/[&<>]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;'}[c]));
const LONG = 5000, LINE = 18;

const TYPES = {
  yaml: /(?<c>(?<=^|\s)#.*)|(?<k>(?<=^\s*(?:-\s+)*)(?:"[^"]*"|'[^']*'|[^\s#'"][^#]*?)(?=:(?:\s|$)))|(?<s>"(?:\\.|[^"\\])*"|'[^']*')|(?<b>(?<=[:\-[,]\s*)(?:true|false|null|yes|no|on|off|~)(?=\s*(?:$|[,\]#])))|(?<n>(?<=[:\-[,]\s*)-?\d+(?:\.\d+)?(?=\s*(?:$|[,\]#])))|(?<v>(?<=[:\-]\s)[&*][\w-]+)/g,
  json: /(?<k>"(?:\\.|[^"\\])*"(?=\s*:))|(?<s>"(?:\\.|[^"\\])*")|(?<b>\b(?:true|false|null)\b)|(?<n>-?\b\d+(?:\.\d+)?(?:[eE][+-]?\d+)?\b)/g,
  sh: /(?<c>(?<=^|\s)#.*)|(?<s>"(?:\\.|[^"\\])*"|'[^']*')|(?<v>\$\{[^}]*\}|\$\w+)|(?<k>\b(?:if|then|else|elif|fi|for|while|do|done|case|esac|function|return|exit|export|local|in)\b)|(?<n>\b\d+\b)/g,
  conf: /(?<c>^\s*[#;].*|(?<=\s)#.*)|(?<b>^\s*\[[^\]]*\])|(?<k>^\s*[\w.-]+(?=\s*[=:\s]))|(?<s>"(?:\\.|[^"\\])*"|'[^']*')|(?<n>(?<=[=\s])\d+(?:\.\d+)?\b)/g};

export const typeOf = name => { const n = name.toLowerCase(), x = n.includes('.') ? n.split('.').pop() : '';
  if (x === 'yaml' || x === 'yml') return 'yaml'; if (x === 'json') return 'json'; if (x === 'log' || n.startsWith('messages')) return 'log';
  if (/^(sh|bash|zsh)$/.test(x) || /^\.(bash|zsh|profile)/.test(n)) return 'sh'; if (/^(conf|cfg|ini|toml|env|service|properties|repo)$/.test(x) || /(^|\.)(hosts|fstab|config)$/.test(n)) return 'conf'; return '' };

// The same colors as parts of a line, for the large-file box.
function spans(line, type) {
  if (type === 'log') return words(line).map(h => [h.at, h.at + h.len, '', `color:${h.color.startsWith('#') ? h.color : `var(--hl-${h.color})`}`]);
  return type ? [...line.matchAll(TYPES[type])].filter(m => m[0]).map(m => [m.index, m.index + m[0].length, 'hl-' + Object.keys(m.groups).find(k => m.groups[k] != null)]) : [];
}

function color(line, type) {
  if (!type) return esc(line);
  let out = '', i = 0;
  if (type === 'log') { for (const h of words(line)) { out += esc(line.slice(i, h.at)) + `<b style="color:${h.color.startsWith('#') ? h.color : `var(--hl-${h.color})`}">${esc(line.substr(h.at, h.len))}</b>`; i = h.at + h.len } return out + esc(line.slice(i)) }
  for (const m of line.matchAll(TYPES[type])) { const kind = Object.keys(m.groups).find(k => m.groups[k] != null); out += esc(line.slice(i, m.index)) + `<b class="hl-${kind}">${esc(m[0])}</b>`; i = m.index + m[0].length }
  return out + esc(line.slice(i));
}

// Past this size the plain text box is too slow to type in, and CodeMirror takes its place.
export const BIG = 200_000;

export function editor(ta, name, bigBox) {
  const box = document.createElement('div'); box.className = 'ed';
  box.innerHTML = '<div class="edfind"><input class="field" aria-label="Find in this file" placeholder="Find" spellcheck="false" autocapitalize="off" autocorrect="off"><small></small><button type="button" class="btn" data-f="up">Previous</button><button type="button" class="btn" data-f="down">Next</button><input class="field" data-r aria-label="Replace with" placeholder="Replace with" spellcheck="false" autocapitalize="off" autocorrect="off"><button type="button" class="btn" data-f="one">Replace</button><button type="button" class="btn" data-f="all">Replace all</button></div><div class="edbody"><pre class="edno" aria-hidden="true"></pre><div class="edtext"><pre class="edhl" aria-hidden="true"></pre><pre class="edmark" aria-hidden="true" hidden></pre></div></div><small class="ednote" hidden></small><div class="edbar"><span></span><span></span><span></span><span style="flex:1"></span><label>Go to line <input class="field" data-g inputmode="numeric" aria-label="Go to line"></label></div>';
  ta.before(box); const [bar, body, note, status] = box.children, [no, area] = body.children, [hl, mark] = area.children; let big = null;
  if (bigBox) { big = bigBox(line => spans(line, typeOf(name))); ta.remove(); ta = big; no.hidden = hl.hidden = true; area.append(big.dom) } else { area.append(ta); ta.wrap = 'off' }
  let found = null;
  const type = typeOf(name), q = bar.firstChild, count = bar.querySelector('small'), rep = bar.querySelector('[data-r]'), jump = status.querySelector('[data-g]'); let lines = [''], long = false, due = 0;
  const paint = () => { due = 0; if (big) return; const first = Math.floor(ta.scrollTop / LINE), n = Math.ceil((ta.clientHeight || 400) / LINE) + 2, shown = lines.slice(first, first + n), y = first * LINE - ta.scrollTop;
    no.textContent = shown.map((_, k) => first + k + 1).join('\n'); no.style.transform = `translateY(${y}px)`;
    if (!long && type) { hl.innerHTML = shown.map(l => color(l, type)).join('\n'); hl.style.transform = `translate(${-ta.scrollLeft}px,${y}px)` }
    mark.hidden = !found; if (found) mark.style.transform = `translate(${-ta.scrollLeft}px,${found.line * LINE - ta.scrollTop}px)` };
  const unmark = () => { found = null; mark.hidden = true };
  const soon = () => { due ||= requestAnimationFrame(paint) };
  const where = () => { const before = ta.value.slice(0, ta.selectionStart).split('\n'), [pos, size, kind] = status.children; pos.textContent = `Line ${before.length}, column ${before.at(-1).length + 1}`; size.textContent = `${lines.length} lines · ${new Blob([ta.value]).size} bytes`; kind.textContent = ({yaml: 'YAML', json: 'JSON', sh: 'Shell', conf: 'Config', log: 'Log'})[type] ?? 'Plain text' };
  const read = () => { lines = ta.value.split('\n'); long = lines.some(l => l.length > LONG); box.classList.toggle('color', !!type && !long); no.style.width = `${String(lines.length).length + 2}ch`;
    note.hidden = !(long && type && !big); note.textContent = 'Colors are off: this file has very long lines.'; where(); soon() };
  ta.addEventListener('input', () => { unmark(); read() }); ta.addEventListener('pointerdown', unmark); ta.addEventListener('scroll', soon); for (const ev of ['keyup', 'pointerup', 'select', 'focus']) ta.addEventListener(ev, where);
  jump.addEventListener('keydown', e => { if (e.key !== 'Enter') return; e.preventDefault(); e.stopPropagation(); const n = Math.max(1, Math.min(lines.length, +jump.value || 1)), at = lines.slice(0, n - 1).reduce((t, l) => t + l.length + 1, 0); ta.focus(); ta.setSelectionRange(at, at + lines[n - 1].length); if (big) big.reveal(at); else ta.scrollTop = Math.max(0, (n - 4) * LINE); where(); soon() });
  // Find: Return goes to the next match, Shift+Return to the one before.
  const seek = back => { const w = q.value.toLowerCase(), t = ta.value.toLowerCase(); unmark(); if (!w) return count.textContent = '';
    let at = back ? t.lastIndexOf(w, ta.selectionStart - 1) : t.indexOf(w, ta.selectionEnd); if (at < 0 || back && ta.selectionStart === 0) at = back ? t.lastIndexOf(w) : t.indexOf(w);
    let all = 0, n = 0; for (let i = t.indexOf(w); i >= 0 && all < 1e6; i = t.indexOf(w, i + w.length)) { all++; if (i <= at) n = all }
    count.textContent = at < 0 ? 'Not found' : `${n} of ${all}`; if (at < 0) return;
    ta.setSelectionRange(at, at + w.length); if (big) return big.reveal(at); const before = t.slice(0, at).split('\n'), col = before.at(-1).length;
    found = {line: before.length - 1}; mark.hidden = false; const from = at - col; mark.innerHTML = `${esc(ta.value.slice(from, at))}<mark>${esc(ta.value.substr(at, w.length))}</mark>`;
    ta.scrollTop = Math.max(0, (before.length - 4) * LINE); ta.scrollLeft = Math.max(0, mark.lastChild.offsetLeft - ta.clientWidth / 2); soon() };
  const open = () => { q.focus(); q.select() };
  // Replace keeps Undo working, so it goes through the same path as typing.
  const put = t => { ta.focus(); if (big) big.insert(t); else document.execCommand('insertText', false, t) };
  // The browser's own insert takes minutes on a large text, so a large one is swapped in, with its own Undo.
  let undo = null; const swap = t => { if (big || t.length < 20000) return put(t); undo = [ta.value, t]; ta.value = t; ta.dispatchEvent(new Event('input')) };
  ta.addEventListener('keydown', e => { if ((e.metaKey || e.ctrlKey) && !e.shiftKey && e.key === 'z' && undo && ta.value === undo[1]) { e.preventDefault(); ta.value = undo[0]; undo = null; ta.dispatchEvent(new Event('input')) } });
  bar.addEventListener('click', e => { const f = e.target.dataset.f, w = q.value; if (!f) return; if (f === 'up') return seek(true); if (f === 'down') return seek(false); if (!w) return q.focus();
    if (ta.readOnly) return; if (f === 'one') { if (ta.value.slice(ta.selectionStart, ta.selectionEnd).toLowerCase() === w.toLowerCase()) put(rep.value); return seek(false) }
    const re = new RegExp(w.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'), 'gi'), n = (ta.value.match(re) ?? []).length; if (!n) return count.textContent = 'Not found'; const next = ta.value.replace(re, () => rep.value); ta.focus(); ta.select(); swap(next); ta.setSelectionRange(0, 0); ta.scrollTop = 0; unmark(); if (!big) read(); count.textContent = `${n} replaced` });
  rep.addEventListener('keydown', e => { if (e.key === 'Enter') { e.preventDefault(); bar.querySelector('[data-f=one]').click() } if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); ta.focus() } });
  q.addEventListener('input', () => { ta.setSelectionRange(0, 0); seek() });
  q.addEventListener('keydown', e => { if (e.key === 'Enter') { e.preventDefault(); seek(e.shiftKey) } if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); unmark(); ta.focus() } });
  box.addEventListener('keydown', e => { if ((e.metaKey || e.ctrlKey) && e.key === 'f') { e.preventDefault(); e.stopPropagation(); open() } });
  read(); ta.focus(); ta.setSelectionRange(0, 0); ta.scrollTop = 0;
  return {find: open, refresh: read, text: ta, close: () => big?.close()};
}
