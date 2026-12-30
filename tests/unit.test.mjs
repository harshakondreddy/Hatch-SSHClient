// Unit tests of the window's pure parts: the split layout, the highlighting and the Windows keys and paths.
// Run: node --test tests/unit.test.mjs   (Node 22 or later, nothing to install)
import {test} from 'node:test'; import assert from 'node:assert/strict';
import * as L from '../ui/layout.js';
import {compile, find, BUILT_IN, hexOf, inkOn} from '../ui/highlight.js';
import {typeOf} from '../ui/editor.js';
import {winKey, slashed, unslashed, psq, localPath, goThere} from '../ui/win.js';

const rng = seed => n => { seed = (seed * 48271) % 2147483647; return seed % n };
const sides = ['left', 'right', 'top', 'bottom'];

test('any run of splitting, closing, moving and resizing leaves a sound layout', () => {
  for (let seed = 1; seed <= 300; seed++) {
    const r = rng(seed); let t = null, next = 1; const have = new Set();
    for (let step = 0; step < 80; step++) {
      const ids = [...have], some = () => ids[r(ids.length)], what = !ids.length ? 0 : ids.length > 14 ? 1 : r(6);
      if (what === 0) { t = L.add(t, ids.length && r(3) ? some() : null, sides[r(4)], next); have.add(next++) }
      else if (what === 1) { const id = some(); t = L.close(t, id); have.delete(id) }
      else if (what === 2) t = L.move(t, some(), some(), [...sides, 'center'][r(5)]);
      else if (what === 3) t = L.even(t);
      else { const {bars} = L.place(t, 0, 0, 1600, 900); if (bars.length) { const b = bars[r(bars.length)]; t = what === 4 ? L.drag(t, b, r(2001) - 1000) : L.equal(t, b) } }
      assert.deepEqual(L.ids(t).sort((a, b) => a - b), [...have].sort((a, b) => a - b), `seed ${seed} step ${step}: panes`);
      if (t) assert.ok(L.valid(t), `seed ${seed} step ${step}: ${JSON.stringify(t)}`);
      const box = L.place(t, 0, 0, 1600, 900).panes;
      for (const [id, p] of Object.entries(box)) assert.ok(p.x >= -1e-6 && p.y >= -1e-6 && p.x + p.w <= 1600.001 && p.y + p.h <= 900.001, `seed ${seed} step ${step}: pane ${id} leaves the window ${JSON.stringify(p)}`);
    }
  }
});

test('a dragged tab has a target only inside the window', () => {
  let t = L.add(null, null, 'right', 1); t = L.add(t, 1, 'right', 2); const box = {w: 800, h: 600};
  assert.equal(L.target(t, box, -1, 5), null); assert.equal(L.target(t, box, 5, 601), null);
  assert.equal(L.target(t, box, 1, 300).side, 'left'); assert.equal(L.target(t, box, 200, 300).side, 'center'); assert.equal(L.target(t, box, 420, 300).at, 2);
});

test('own words: plain text is plain, patterns are patterns, broken ones do nothing', () => {
  assert.equal(compile({text: ''}), null); assert.equal(compile({text: ' , ,'}), null);
  assert.equal(compile({text: '(', pattern: true}), null); assert.equal(compile({text: 'a*', pattern: true}), null);
  assert.deepEqual('a.b axb A.B'.match(compile({text: 'a.b'})), ['a.b', 'A.B']);
  assert.deepEqual('one two One'.match(compile({text: 'one, two', capitals: true})), ['one', 'two']);
  assert.deepEqual('cat concat cät cats'.match(compile({text: 'cat,cät', whole: true})), ['cat', 'cät']);
  for (const special of ['.*', '[x]', '(', ')', '\\', '^$', '{2}', '|', '?']) assert.deepEqual(`_${special}_`.match(compile({text: special})), [special], special);
});

test('highlights never overlap, stay inside the line and never hang', () => {
  const words = 'error warning ok 10.0.0.1 /var/log/syslog 2026-12-29 10:00:00 failed running | ( 漢 é 🦀'.split(' '), r = rng(7);
  const own = [{text: 'err', color: 'blue'}, {text: 'o.*?g', pattern: true, color: 'pink'}, {text: '(a+)+$', pattern: false, color: 'red'}];
  const start = Date.now();
  for (let i = 0; i < 400; i++) {
    const line = Array.from({length: r(40)}, () => words[r(words.length)]).join([' ', '', ':'][r(3)]);
    let end = 0; for (const h of find(line, own.map(w => ({...w})), BUILT_IN)) { assert.ok(h.at >= end && h.len > 0 && h.at + h.len <= line.length, `${line}: ${JSON.stringify(h)}`); end = h.at + h.len }
  }
  find('a'.repeat(4000), [], BUILT_IN); find('/a'.repeat(2000), [], BUILT_IN); find('1.'.repeat(2000), [], BUILT_IN);
  assert.deepEqual(find('error '.repeat(1000), [], BUILT_IN), []);   // very long lines are left alone
  assert.ok(Date.now() - start < 3000, `took ${Date.now() - start} ms`);
});

test('the editor knows what kind of file it has', () => {
  for (const [name, type] of [['a.YAML', 'yaml'], ['x.yml', 'yaml'], ['a.json', 'json'], ['app.log', 'log'], ['messages-20260101', 'log'], ['run.sh', 'sh'], ['.bashrc', 'sh'], ['sshd_config', ''], ['config', 'conf'], ['etc.hosts', 'conf'], ['nginx.conf', 'conf'], ['notes', ''], ['a.bin', '']])
    assert.equal(typeOf(name), type, name);
});

test('colors are always usable', () => {
  assert.equal(hexOf('#aBc123'), '#aBc123'); for (const bad of ['', 'nope', '#12', 'url(x)', undefined]) assert.equal(hexOf(bad), '#8D99A8');
  assert.equal(inkOn('#FFFFFF'), '#0E1218'); assert.equal(inkOn('#000000'), '#FFFFFF');
});

test('Windows: Ctrl with a letter belongs to the shell, AltGr types', () => {
  const key = (code, c = false, s = false, a = false) => winKey({code, ctrlKey: c, shiftKey: s, altKey: a, metaKey: false});
  for (const letter of 'ABCDEFGHIJKLMNOPQRSTUVWXYZ') {
    const got = key('Key' + letter, true); assert.ok(got === null || letter === 'C' || letter === 'V', `Ctrl+${letter} is ${got}`);
    assert.equal(key('Key' + letter, true, false, true), null, `AltGr+${letter}`); assert.equal(key('Key' + letter), null); assert.equal(key('Key' + letter, false, true), null);
  }
  assert.equal(key('Digit2', true, false, true), null); assert.equal(winKey({code: 'KeyT', ctrlKey: true, shiftKey: true, metaKey: true}), null);
  assert.equal(key('F5'), 'none'); assert.equal(key('Digit9', true), 'tab9');
});

test('Windows: paths go there and back, PowerShell gets one word', () => {
  for (const p of ['C:\\', 'C:\\Users\\me', 'D:\\a b\\é', '\\\\server\\share\\x']) assert.equal(unslashed(slashed(p)).replaceAll('/', '\\'), p, p);
  assert.equal(slashed('C:\\a'), '/C:/a'); assert.equal(unslashed('/C:'), 'C:/'); assert.equal(unslashed('/etc/x'), '/etc/x');
  for (const s of ["it's", 'a b', '$env:x', '`n', 'a;b', '(1)', '‘q’', '']) { const q = psq(s); assert.ok(q.startsWith("'") && q.endsWith("'"), s); assert.equal(q.slice(1, -1).replace(/(['‘’‚‛])\1/g, '$1'), s) }
});

test('a path on this PC is written for the shell that was opened', () => {
  const f = '/C:/Users/me/My files';
  assert.equal(localPath('ps', f), "'C:/Users/me/My files'"); assert.equal(localPath(undefined, f), localPath('ps', f));
  assert.equal(localPath('cmd', f), '"C:\\Users\\me\\My files"'); assert.equal(localPath('wsl', f), "'/mnt/c/Users/me/My files'");
  assert.equal(goThere('cmd', f), 'cd /d "C:\\Users\\me\\My files"'); assert.equal(goThere('wsl', "/D:/it's"), "cd '/mnt/d/it'\\''s'");
});
