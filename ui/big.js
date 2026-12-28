// A large file in the editor. The web engine's own text box lays out the whole file again at every key
// (0.4 s at 2 MB), so here CodeMirror draws only the lines on screen. It answers to the same names as a
// text box, so the editor's Find, Go to line and Save work on it unchanged.
import {EditorState, Compartment, RangeSetBuilder, EditorView, ViewPlugin, Decoration, lineNumbers, drawSelection, keymap, history, standardKeymap, historyKeymap} from './vendor/cm.js';

/** `spans(line)` gives [from, to, class, style] for the colored parts of one line. */
export function bigBox(spans) {
  const locked = new Compartment(), changed = [], moved = [], paint = view => {
    const b = new RangeSetBuilder();
    for (const {from, to} of view.visibleRanges) for (let at = from; at <= to;) { const l = view.state.doc.lineAt(at); if (l.length <= 5000) for (const [i, j, cls, style] of spans(l.text)) b.add(l.from + i, l.from + j, Decoration.mark({class: cls, attributes: style ? {style} : undefined})); at = l.to + 1 }
    return b.finish() };
  const colors = ViewPlugin.define(view => ({marks: paint(view), update(u) { if (u.docChanged || u.viewportChanged) this.marks = paint(u.view) }}), {decorations: v => v.marks});
  const tab = view => { if (!view.state.readOnly) view.dispatch(view.state.replaceSelection('  '), {userEvent: 'input', scrollIntoView: true}); return true };
  // Return starts a plain new line, as in the small editor: no indent is added and no space removed.
  const line = view => { if (!view.state.readOnly) view.dispatch(view.state.replaceSelection('\n'), {userEvent: 'input', scrollIntoView: true}); return true };
  // Only what a Mac text box has: moving, selecting, deleting. No shortcuts that move or delete whole lines.
  const keys = [{key: 'Tab', run: tab}, {key: 'Enter', run: line, shift: line}, ...standardKeymap.filter(k => k.key !== 'Enter'), ...historyKeymap];
  const state = doc => EditorState.create({doc, extensions: [lineNumbers(), history(), drawSelection(), colors, locked.of([]), keymap.of(keys), EditorView.editorAttributes.of({class: 'cm-big', id: 'tx'}),
    EditorView.contentAttributes.of({'aria-label': 'File content', spellcheck: 'false', autocapitalize: 'off', autocorrect: 'off'}), EditorView.updateListener.of(u => { if (u.docChanged) for (const f of changed) f(); if (u.selectionSet) for (const f of moved) f() })]});
  const view = new EditorView({state: state('')}); 
  // Edit > Select All reaches only the lines that are drawn. That selection is widened to the whole file.
  const every = () => { const s = getSelection(); if (!s.rangeCount || !view.dom.contains(s.anchorNode)) return; const a = view.viewport, d = view.state.doc.length, c = view.contentDOM.textContent;
    if ((a.from > 0 || a.to < d) && c && s.getRangeAt(0).toString().length >= c.length) view.dispatch({selection: {anchor: 0, head: d}}) };
  document.addEventListener('selectionchange', every, true); // before the editor reads the selection itself
  let text = '', of = view.state.doc;
  const box = {
    dom: view.dom,
    get value() { const d = view.state.doc; if (d !== of) { of = d; text = d.toString() } return text },
    // A new file starts with its own history, so Undo cannot empty it.
    set value(t) {
      // Edit > Undo only reaches the editor once the web view has something of its own to undo.
      view.focus(); document.execCommand('insertText', false, ' '); view.setState(state(t)); for (const f of changed) f() },
    get selectionStart() { return view.state.selection.main.from }, get selectionEnd() { return view.state.selection.main.to },
    setSelectionRange(a, b) { view.dispatch({selection: {anchor: a, head: b}}) },
    select() { box.setSelectionRange(0, view.state.doc.length) },
    insert(t) { view.dispatch(view.state.replaceSelection(t), {userEvent: 'input'}) },
    /** Brings a place into the middle of the box. */
    reveal(at) { view.dispatch({effects: EditorView.scrollIntoView(at, {y: 'center', x: 'center'})}) },
    get scrollTop() { return view.scrollDOM.scrollTop }, set scrollTop(v) { view.scrollDOM.scrollTop = v },
    get readOnly() { return view.state.readOnly }, set readOnly(v) { view.dispatch({effects: locked.reconfigure(EditorState.readOnly.of(v))}) },
    get isConnected() { return view.dom.isConnected },
    set onkeydown(f) { view.dom.onkeydown = f },
    focus() { view.focus() },
    addEventListener(kind, f) { if (kind === 'input') changed.push(f); else if (kind === 'select') moved.push(f); else view.dom.addEventListener(kind, f) },
    /** Lets the file go once the editor closes. */
    close() { document.removeEventListener('selectionchange', every, true); view.destroy() },
  };
  return box;
}
