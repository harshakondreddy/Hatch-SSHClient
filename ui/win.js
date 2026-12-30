// What the window does differently on Windows: the keys, the words and how a path is typed. Ctrl belongs to the
// shell in a terminal, so the app's own shortcuts are Ctrl+Shift, as in Windows Terminal.
export const WIN = /Windows/.test(navigator.userAgent);
export const PC = WIN ? 'This PC' : 'This Mac', here = WIN ? 'this PC' : 'this Mac';

const SHIFT = {KeyT: 'new', KeyN: 'add', KeyK: 'palette', KeyP: 'palette', KeyF: 'find', KeyB: 'side', KeyW: 'close', KeyL: 'clear', KeyO: 'own', KeyC: 'copy', KeyV: 'paste',
  BracketRight: 'next', BracketLeft: 'prev', Backslash: 'right', ArrowUp: 'up', ArrowDown: 'down-prompt'};
const PLAIN = {Comma: 'settings', Equal: 'bigger', NumpadAdd: 'bigger', Minus: 'smaller', NumpadSubtract: 'smaller', Digit0: 'normal', Numpad0: 'normal', KeyC: 'copy-some', KeyV: 'paste'};
/** What a key press means to the app, or null when it is for the terminal or the text box. */
export function winKey(e) {
  if (e.altKey) return e.shiftKey && !e.ctrlKey && e.code === 'Backslash' ? 'down' : null;   // Ctrl+Alt is AltGr
  if (e.code === 'F5') return 'none';                                                        // reloading loses every tab
  if (!e.ctrlKey || e.metaKey) return null;
  if (e.code === 'Tab') return e.shiftKey ? 'prev' : 'next';
  if (/^Digit[1-9]$/.test(e.code) && !e.shiftKey) return 'tab' + e.code.slice(5);
  return (e.shiftKey ? SHIFT[e.code] : PLAIN[e.code]) ?? null;
}

/** A path on this PC, as the shell that This PC opened writes it: Command Prompt, WSL or PowerShell. */
export const localPath = (shell, f) => shell === 'cmd' ? `"${unslashed(f).replaceAll('/', '\\')}"`
  : shell === 'wsl' ? "'" + unslashed(f).replace(/^([A-Za-z]):/, (_, d) => '/mnt/' + d.toLowerCase()).replaceAll("'", "'\\''") + "'" : psq(unslashed(f));
export const goThere = (shell, f) => `${shell === 'cmd' ? 'cd /d' : shell === 'wsl' ? 'cd' : 'Set-Location -LiteralPath'} ${localPath(shell, f)}`;
/** "/C:/Users/me" is how the window writes C:\Users\me. */
export const slashed = p => /^[A-Za-z]:/.test(p) ? '/' + p.replaceAll('\\', '/') : p.replaceAll('\\', '/');
export const unslashed = p => p.replace(/^\/([A-Za-z]:)/, '$1').replace(/^([A-Za-z]:)$/, '$1/');
/** A path or a word for PowerShell, on this PC. */
export const psq = s => /^[\w./:-]+$/.test(s) ? s : `'${s.replace(/['‘’‚‛]/g, '$&$&')}'`;

export const KEYS = [['Servers', 'Ctrl Shift T'], ['Search servers and actions', 'Ctrl Shift K'], ['Add server', 'Ctrl Shift N'], ['Split right', 'Ctrl Shift \\'], ['Split down', 'Alt Shift \\'],
  ['Close terminal', 'Ctrl Shift W'], ['Find in terminal', 'Ctrl Shift F'], ['Clear terminal', 'Ctrl Shift L'], ['Files', 'Ctrl Shift B'], ['Terminal in its own window', 'Ctrl Shift O'],
  ['Next or previous tab', 'Ctrl Tab and Ctrl Shift Tab'], ['Tab 1 to 9', 'Ctrl 1 to Ctrl 9'], ['Jump between prompts', 'Ctrl Shift ↑ and ↓'], ['Copy', 'Ctrl C on a selection, or Ctrl Shift C'],
  ['Paste', 'Ctrl V'], ['Text size in this terminal', 'Ctrl = and Ctrl -, Ctrl 0 to reset'], ['Settings', 'Ctrl ,']];
