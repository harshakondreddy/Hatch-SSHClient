import {here} from './win.js';
// The parts added after 0.3.0: hover names, many servers at once, group settings, session logs, SSH keys.
let A;
export const init = a => { A = a };

// ---------- many servers at once: ⌘-click, ⇧-click or draw a box; drag the picked ones onto a group to move them
export const picked = new Set();
let last = null, swept = 0;
// The bar sits beside This Mac, where there is room. Scrolled past it, or with no room, it floats at the bottom.
let seen;
function place(bar) {
  const me = document.querySelector('#sl [data-h="local"]'), card = me?.parentElement, below = () => { bar.className = ''; A.$('lb').append(bar) };
  const beside = () => { if (card.hidden) return below(); bar.className = 'beside'; card.append(bar); const b = bar.getBoundingClientRect(), c = card.getBoundingClientRect(), m = me.getBoundingClientRect(); if (b.right > c.right + 1 || b.left < m.right || b.top > m.bottom - 4) below() };
  seen?.disconnect();
  if (!me || card.hidden) return below();
  beside();
  seen = new IntersectionObserver(([e]) => !picked.size ? null : e.isIntersecting ? beside() : below(), {threshold: .9}); seen.observe(me);
}
const rows = () => [...document.querySelectorAll('#sl [data-h]')].filter(x => x.dataset.h !== 'local' && !x.dataset.h.startsWith('quick:'));
function paint() {
  for (const x of rows()) x.classList.toggle('pick2', picked.has(x.dataset.h));
  let bar = document.getElementById('picked');
  if (!picked.size) { seen?.disconnect(); return bar?.remove() }
  if (!bar) { bar = document.createElement('div'); bar.id = 'picked'; A.$('lb').append(bar) }
  bar.innerHTML = `<b>${picked.size} selected</b><button class="btn main" data-o="tabs"><span>Connect<i> in tabs</i></span></button><button class="btn" data-o="split"><span><i>Connect s</i><u>S</u>ide by side</span></button><button class="btn" data-o="run"><span>Run<i> a command</i></span></button><button class="ib" data-o="clear" aria-label="Clear the selection">${A.I('x', 13)}</button>`;
  bar.onclick = e => { e.stopPropagation(); const o = e.target.closest('[data-o]')?.dataset.o; if (o === 'run') A.many([...picked]); if (o === 'tabs') openPicked(false); if (o === 'split') openPicked(true); if (o === 'clear') { picked.clear(); paint() } };
  place(bar);
}
// A deleted server leaves the selection; with no name, all of it goes.
export const forget = id => { if (!picked.size) return; if (id) picked.delete(id); else picked.clear(); paint() };
export const repaint = () => { if (picked.size) paint() };
// Escape lets go of a selection before it closes the screen.
export function unpick() { if (!picked.size) return false; picked.clear(); paint(); document.activeElement?.blur(); return true }
export function picking(e, h) {
  if (Date.now() - swept < 300) return true;
  if (h === 'local') return false;
  if (e.metaKey || e.ctrlKey) { picked.has(h) ? picked.delete(h) : picked.add(h); last = h; paint(); return true }
  if (e.shiftKey && last) { const N = rows().map(x => x.dataset.h), [i, j] = [N.indexOf(last), N.indexOf(h)].sort((a, b) => a - b); for (const x of N.slice(Math.max(0, i), j + 1)) picked.add(x); paint(); return true }
  last = h; if (picked.size && !e.target.closest('button')) { picked.clear(); paint() }
  return false;
}
export function marquee(panel) {
  picked.size && paint();
  panel.onpointerdown = e => {
    if (e.button || e.pointerType === 'touch' || e.target.closest('button,input,select,label,header,.pages,#picked') || !e.target.closest('#lb')) return;
    const x0 = e.clientX, y0 = e.clientY, card = e.target.closest('#sl [data-h]'), move = !!card && !!A.D().Hosts.find(h => h.id === card.dataset.h && !h.local);
    let on = false, band = null, into = null;
    const still = s => s.preventDefault(); getSelection()?.removeAllRanges(); addEventListener('selectstart', still); // a drag never marks text
    const groupAt = m => { const el = document.elementFromPoint(m.clientX, m.clientY), h4 = el?.closest('#sl h4') ?? el?.closest('#sl .card')?.previousElementSibling; const g = h4?.querySelector('[data-g]')?.dataset.g; return g && g !== 'Local' ? h4 : null };
    const mv = m => {
      if (!on && Math.hypot(m.clientX - x0, m.clientY - y0) < 6) return;
      if (!on) { if (move && !picked.has(card.dataset.h)) { picked.clear(); picked.add(card.dataset.h); paint() } on = true; band = document.createElement('div'); band.id = move ? 'chip2' : 'band'; if (move) band.className = 'drag-chip'; document.body.append(band) }
      if (move) { into?.classList.remove('drop'); into = groupAt(m); into?.classList.add('drop'); band.textContent = into ? `Move ${picked.size} to ${into.querySelector('[data-g]').dataset.g}` : picked.size > 1 ? `${picked.size} servers` : card.querySelector('b').textContent; band.style.transform = `translate(${m.clientX + 12}px,${m.clientY + 12}px)`; return }
      const x = Math.min(x0, m.clientX), y = Math.min(y0, m.clientY), w = Math.abs(m.clientX - x0), h = Math.abs(m.clientY - y0);
      Object.assign(band.style, {left: x + 'px', top: y + 'px', width: w + 'px', height: h + 'px'});
      picked.clear(); for (const r of rows()) { const b = r.getBoundingClientRect(); if (b.height && b.left < x + w && b.right > x && b.top < y + h && b.bottom > y) picked.add(r.dataset.h) } paint();
    };
    const up = async m => {
      removeEventListener('selectstart', still); removeEventListener('pointermove', mv); removeEventListener('pointerup', up); removeEventListener('pointercancel', up); band?.remove(); into?.classList.remove('drop');
      if (!on) { if (!card && picked.size) { picked.clear(); paint() } return }
      swept = Date.now();
      if (move && into && m.type === 'pointerup') { const g = into.querySelector('[data-g]').dataset.g, n = picked.size; for (const h of A.D().Hosts) if (picked.has(h.id)) h.group = g === 'Servers' ? '' : g; picked.clear(); paint(); await A.save('Hosts'); A.serverList(); A.toast(`Moved ${n} to ${g}`) }
    };
    addEventListener('pointermove', mv); addEventListener('pointerup', up); addEventListener('pointercancel', up);
  };
}
export function openMany(ids, split) {
  const go = () => {
    let first = true, at = null, n = 0;
    for (const h of ids) { if (split && !first) at = A.connect(h, {at, side: 'right'})?.id ?? at; else at = A.connect(h)?.id ?? at; first = false;
      // Side by side turns into a grid after four.
      if (split && ++n % 4 === 0) first = true }
    if (split) A.setEven();
  };
  if (ids.length < 9) return go();
  A.sheet(`<h2>Open ${ids.length} terminals?</h2><p>Each one logs in on its own.</p>${A.row(A.cancel, '<button class="btn main" id="ok">Open all</button>')}`); A.$('ok').onclick = () => { A.closeSheet(); go() };
}
export function openPicked(split) { const ids = [...picked]; picked.clear(); seen?.disconnect(); document.getElementById('picked')?.remove(); openMany(ids, split) }

// ---------- settings that every server of a group shares
export function groupSheet(name) {
  const {esc, D, yes, row, cancel, $} = A, g = D().Groups.find(x => x.name === name) ?? {name};
  const opt = (v, t, now) => `<option value="${esc(v)}"${(now ?? '') === v ? ' selected' : ''}>${esc(t)}</option>`;
  const area = (id, v, ph) => `<textarea class="field cmds" id="${id}" rows="2" placeholder="${ph}" spellcheck="false" autocapitalize="off" autocorrect="off">${esc(v)}</textarea>`;
  const sw = (id, t, small, on) => `<label class="opt"><span>${t}<br><small>${small}</small></span><input type="checkbox" class="sw" id="${id}"${on ? ' checked' : ''}></label>`;
  A.sheet(`<h2>Group ${esc(name)}</h2><p>Used by every server in this group that has no setting of its own.</p><div class="form"><div><label>Login<select class="field" id="gl1">${opt('', 'Same as all servers', g.login)}${D().Logins.map(l => opt(l.id, l.name, g.login)).join('')}</select></label><label>Jump host<select class="field" id="gj">${opt('', 'Same as all servers', g.jump)}${D().Hosts.filter(h => h.group !== name).map(h => opt(h.name, h.name, g.jump)).join('')}</select></label></div><label>Startup commands${area('gc', g.after, 'One per line')}</label><label>Environment variables${area('ge', g.env, 'NAME=value, one per line')}</label>${sw('gr', 'Become root (sudo su)', 'After login', yes(g.root))}${sw('gf', 'Forward my SSH agent', `Lets these servers use the keys on ${here} while connected`, yes(g.forward))}${sw('gp', 'Protect this group', 'Left out of typing into all terminals, and a paste of several lines asks first', yes(g.prod) || /prod/i.test(name))}</div>${row('<span></span>', cancel, '<button class="btn main" id="ok">Save</button>')}`, {wide: true});
  $('ok').onclick = async () => { const n = {...D().Groups.find(x => x.name === name), name, login: $('gl1').value, jump: $('gj').value, after: $('gc').value.trim(), env: $('ge').value.trim(), root: $('gr').checked, forward: $('gf').checked, prod: $('gp').checked}; A.closeSheet(); D().Groups = [...D().Groups.filter(x => x.name !== name), n]; await A.save('Groups'); A.toast(`Saved for ${name}. It applies from the next connection`) };
}

// ---------- saved output
const text = p => { if (p.nap) return p.nap.text.replace(/\x1b\[[0-9;?]*[A-Za-z]/g, '').replace(/\r/g, '').split('\n').map(l => l.trimEnd()).join('\n').replace(/\n+$/, ''); const b = p.term.buffer.normal, out = []; for (let i = 0; i < b.length; i++) { const l = b.getLine(i); if (!l) continue; const s = l.translateToString(true); l.isWrapped && out.length ? out[out.length - 1] += s : out.push(s) } return out.join('\n').replace(/\n+$/, '') };
const view = (title, body, extra = '') => { A.sheet(`<h2>${A.esc(title)}</h2>${extra}<pre id="kout">${A.esc(body) || 'Nothing yet.'}</pre>${A.row('<button class="btn" id="cp">Copy all</button>', '<span></span>', '<button class="btn main" data-shut>Close</button>')}`, {wide: true}); A.$('cp').onclick = () => navigator.clipboard?.writeText(body).then(() => A.toast('Copied'), () => A.toast('Could not copy here')); const o = A.$('kout'); o.scrollTop = o.scrollHeight };
export async function saveOutput(p) {
  const body = text(p), name = `${p.name}.log`.replace(/[^\w.-]+/g, '-');
  try { const where = await A.api('save_output', {name, text: body}); view(`Output of ${p.name}`, body, `<p>Saved to ${A.esc(where)}</p>`) } catch (e) { A.toast(e) }
}

// ---------- session logs
export async function logsPage(page) {
  const {esc, cfg, size, when} = A;
  const line = (label, small, ctl) => `<div class="line"><span>${label}${small ? `<br><small>${small}</small>` : ''}</span>${ctl}</div>`;
  const shown = page.firstChild, L = await A.api('logs').catch(() => []) ?? []; if (page.firstChild !== shown) return;   // another page was chosen meanwhile
  const total = L.reduce((n, x) => n + x.size, 0);
  page.innerHTML = `<div class="card">${line('Record every session', 'What the server prints. A password you type is not printed, so it is not recorded', `<input type="checkbox" class="sw" id="lg" aria-label="Record every session"${cfg.logs ? ' checked' : ''}>`)}${line('Keep for', 'Older logs are deleted', `<select class="field" id="logdays" aria-label="Days to keep" style="width:130px">${[2, 5].map(n => `<option value="${n}"${+cfg.logDays === n ? ' selected' : ''}>${n} days</option>`).join('')}</select>`)}${line('Most space used', 'The oldest go first', `<select class="field" id="lm" aria-label="Most space" style="width:130px">${[10, 25, 50].map(n => `<option value="${n}"${+cfg.logMb === n ? ' selected' : ''}>${n} MB</option>`).join('')}</select>`)}</div><h4>Saved logs · ${L.length} · ${size(total)}</h4><input class="field" id="lq" type="search" placeholder="Search all logs" aria-label="Search all logs" spellcheck="false" autocapitalize="off" autocorrect="off" style="width:100%;margin-bottom:8px"><div class="card" id="loghits" hidden></div><div class="card" id="ll">${L.map(x => `<div class="line" data-id="${esc(x.id)}"><span>${esc(x.name)}<br><small>${when(x.time)} · ${size(x.size)}${x.open ? ' · still recording' : ''}</small></span><button class="btn" data-v>Open</button><button class="ib" data-d aria-label="Delete this log">${A.I('bin', 14)}</button></div>`).join('') || '<p class="note" style="padding-top:11px">No logs yet. Connect to a server and they appear here.</p>'}</div>${L.length ? '<p style="text-align:right;margin:8px 0"><button class="btn red" id="lc">Delete all logs</button></p>' : ''}`;
  const keep = () => { cfg.logs = A.$('lg').checked; cfg.logDays = +A.$('logdays').value; cfg.logMb = +A.$('lm').value; A.keepCfg() };
  page.onchange = e => { if (e.target.id !== 'lq') keep() };
  let wait = 0, turn = 0;
  A.$('lq').oninput = () => { clearTimeout(wait); const q = A.$('lq').value.trim(), mine = ++turn; if (!q) { A.$('loghits').hidden = true; A.$('ll').hidden = false; return }
    wait = setTimeout(async () => { const R = await A.api('log_find', {q}).catch(() => null), f = A.$('loghits'); if (!f || mine !== turn || !R) return; const at = t => { const i = t.toLowerCase().indexOf(q.toLowerCase()), from = Math.max(0, i - 40); return (from ? '…' : '') + esc(t.slice(from, i)) + '<mark>' + esc(t.slice(i, i + q.length)) + '</mark>' + esc(t.slice(i + q.length, i + 120)) };
      f.innerHTML = R.hits.map(x => `<div class="line" data-id="${esc(x.id)}"><span style="min-width:0;overflow:hidden"><code style="white-space:pre;display:block;overflow:hidden;text-overflow:ellipsis">${at(x.line)}</code><small>${esc(x.name)} · ${when(x.time)}</small></span><button class="btn" data-v>Open</button></div>`).join('') + (R.more ? '<p class="note">More lines match. Type more to narrow it down.</p>' : '') || '<p class="note" style="padding-top:11px">Nothing found in the saved logs.</p>'; f.hidden = false; A.$('ll').hidden = true }, 200) };
  page.onclick = async e => {
    if (e.target.id === 'lc') { if (!e.target.sure) { e.target.sure = true; e.target.textContent = 'Delete them for good?'; return } await A.api('log_drop', {}); return logsPage(page) }
    const id = e.target.closest('[data-id]')?.dataset.id; if (!id) return;
    if (e.target.closest('[data-d]')) { await A.api('log_drop', {id}); return logsPage(page) }
    if (e.target.closest('[data-v]')) { const x = L.find(y => y.id === id); view(x.name, await A.api('log_read', {id})) }
  };
}

// ---------- a new SSH key
export function newKey() {
  const {$, row, cancel, esc} = A;
  A.sheet(`<h2>New SSH key</h2><div class="form"><div><label>Name<input class="field" id="kn" value="id_hatch" spellcheck="false" autocapitalize="off" autofocus></label><label>Type<select class="field" id="kt2"><option value="ed25519">ED25519 (recommended)</option><option value="rsa">RSA 4096 (old servers)</option></select></label></div><label>Passphrase<input class="field" id="kpp" type="password" autocomplete="off" placeholder="Optional, protects the key file"></label><label>User name for this login<input class="field" id="ku" spellcheck="false" autocapitalize="off" placeholder="${esc(A.me())}"></label></div>${row('<span></span>', cancel, '<button class="btn main" id="ok">Create key</button>')}`);
  $('ok').onclick = async () => {
    const name = $('kn').value.trim(); if (!/^[\w.-]+$/.test(name)) return A.toast('Use letters, numbers, dots and dashes in the name');
    if (A.D().Logins.some(l => l.name.toLowerCase() === name.toLowerCase())) return A.toast('That name is taken');
    let k; try { k = await A.api('keygen', {name, kind: $('kt2').value, phrase: $('kpp').value}) } catch (e) { return A.toast(e) }
    const user = $('ku').value.trim() || A.me();
    A.D().Logins = [...A.D().Logins, {id: crypto.randomUUID().slice(0, 8), name, user, kind: 'file', file: k.file, pw: false, phrase: k.phrase}];
    A.closeSheet(); await A.save('Logins'); A.lib('logins');
    A.sheet(`<h2>Key created</h2><p>Saved as ${esc(k.file)}. Add this public line to <code>~/.ssh/authorized_keys</code> on each server.</p><code class="fp" style="user-select:text;-webkit-user-select:text">${esc(k.public)}</code>${row('<button class="btn" id="cp">Copy public key</button>', '<span></span>', '<button class="btn main" data-shut>Done</button>')}`);
    $('cp').onclick = () => navigator.clipboard?.writeText(k.public).then(() => A.toast('Copied'), () => A.toast('Could not copy here'));
  };
}
