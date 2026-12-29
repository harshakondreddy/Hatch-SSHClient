import {WIN, psq} from './win.js';
// The Kubernetes screen. Clusters are kept like servers: a list, connect to the ones you need, switch between
// them, disconnect when done. It only reads. A shell in a pod opens in a terminal tab.
let A;
export const init = a => { A = a };

// Kept while the app runs, so leaving the screen does not disconnect.
const open = new Map(), pasted = new Map();   // id → what is being looked at; id → pasted kubeconfig (memory only)
let view = null, hunt = '';

const NAME = ['NAME', 'name', 'minmax(220px,2fr)'], NS = ['NAMESPACE', 'ns', '130px'], AGE = ['AGE', 'age', '56px'];
const KINDS = {
  pods: ['Pods', [NS, NAME, ['READY', 'ready', '64px'], ['STATUS', 'status', '140px'], ['RESTARTS', 'restarts', '86px'], AGE, ['NODE', 'node', '110px']]],
  deployments: ['Deployments', [NS, NAME, ['READY', 'ready', '64px'], ['UP-TO-DATE', 'updated', '96px'], ['AVAILABLE', 'available', '90px'], AGE]],
  statefulsets: ['StatefulSets', [NS, NAME, ['READY', 'ready', '64px'], AGE]],
  daemonsets: ['DaemonSets', [NS, NAME, ['DESIRED', 'desired', '72px'], ['READY', 'ready', '64px'], AGE]],
  jobs: ['Jobs', [NS, NAME, ['COMPLETIONS', 'completions', '110px'], ['STATUS', 'status', '110px'], AGE]],
  cronjobs: ['CronJobs', [NS, NAME, ['SCHEDULE', 'schedule', '130px'], ['LAST RUN', 'last', '90px'], AGE]],
  services: ['Services', [NS, NAME, ['TYPE', 'type', '110px'], ['CLUSTER-IP', 'ip', '120px'], ['PORTS', 'ports', '160px'], AGE]],
  ingresses: ['Ingresses', [NS, NAME, ['HOSTS', 'hosts', 'minmax(180px,1fr)'], ['ADDRESS', 'ip', '120px'], AGE]],
  configmaps: ['ConfigMaps', [NS, NAME, ['KEYS', 'keys', 'minmax(200px,1fr)'], AGE]],
  secrets: ['Secrets', [NS, NAME, ['TYPE', 'type', '230px'], ['KEYS', 'keys', 'minmax(160px,1fr)'], AGE]],
  pvcs: ['Volume claims', [NS, NAME, ['STATUS', 'status', '90px'], ['SIZE', 'size', '70px'], ['CLASS', 'class', '120px'], AGE]],
  nodes: ['Nodes', [NAME, ['STATUS', 'status', '90px'], ['ROLES', 'roles', '120px'], ['VERSION', 'version', '90px'], ['IP', 'ip', '110px'], AGE]],
  namespaces: ['Namespaces', [NAME, ['STATUS', 'status', '110px'], ['PODS', 'pods', '64px'], AGE]],
  events: ['Events', [NS, ['AGE', 'age', '56px'], ['TYPE', 'type', '80px'], ['REASON', 'reason', '120px'], ['OBJECT', 'name', 'minmax(200px,1fr)'], ['MESSAGE', 'message', 'minmax(260px,2fr)']]]};
const GROUPS = [['Workloads', ['pods', 'deployments', 'statefulsets', 'daemonsets', 'jobs', 'cronjobs']], ['Network', ['services', 'ingresses']], ['Config', ['configmaps', 'secrets']], ['Storage', ['pvcs']], ['Cluster', ['nodes', 'namespaces', 'events']]];
const MOST = 500; // rows drawn at once: more makes every click slow
const tone = s => /^(Running|Active|Completed|Complete|Ready|Bound|Normal)$/.test(s) ? 'var(--ok)' : /Pending|Creating|Terminating|Progressing/.test(s) ? 'var(--root)' : 'var(--bad)';
const shq = s => String(s).startsWith('~/') ? '~/' + shq(String(s).slice(2)) : /^[\w./-]+$/.test(s) ? s : `'${String(s).replace(/'/g, `'\\''`)}'`;
const age = a => { const n = parseFloat(a) || 0; return /s$/.test(a) ? n / 60 : /d$/.test(a) ? n * 1440 : /h$/.test(a) ? n * 60 : n };
const order = (key, dir) => (a, b) => dir * (key === 'age' || key === 'last' ? age(a[key]) - age(b[key]) : String(a[key] ?? '').localeCompare(String(b[key] ?? ''), undefined, {numeric: true}));

const all = () => A.D().Clusters ?? [];
const byId = id => all().find(c => c.id === id);
// A pasted kubeconfig stays here and goes along with each question; a disconnected cluster lets its connection go.
const text = id => byId(id)?.source === 'paste' ? pasted.get(id) ?? '' : undefined;
const drop = id => { open.delete(id); A.api('kube_close', {cluster: id}).catch(() => {}) };
const host = c => A.D().Hosts.find(h => h.id === c.host);
const from = c => c.source === 'file' ? `File ${c.config}` : c.source === 'paste' ? 'Pasted kubeconfig' : `kubectl on ${host(c)?.name ?? 'a server that is gone'}`;
const copy = t => navigator.clipboard?.writeText(t).then(() => A.toast('Copied'), () => A.toast('Could not copy here'));

export function kubeScreen(page, top) {
  for (const id of [...open.keys()]) if (!byId(id)) open.delete(id);
  if (view && !open.has(view)) view = null;
  // The list of clusters is centered like Servers; an open cluster takes the whole width.
  const draw = () => { page.classList.toggle('wide', !!view); page.classList.toggle('srvs', !view); return view ? session(page, top, draw) : list(page, top, draw) };
  draw();
}

// The clusters you are connected to, to switch between them.
const bar = () => open.size ? `<div class="kbar"><button class="chip ${view ? '' : 'on'}" data-v="">${A.I('list', 12)}Clusters</button>${[...open.keys()].map(id => `<span class="chip ${view === id ? 'on' : ''}"><button data-v="${A.esc(id)}"><i class="dot"></i><span>${A.esc(byId(id).name)}</span></button><button data-off="${A.esc(id)}" aria-label="Disconnect ${A.esc(byId(id).name)}" title="Disconnect">${A.I('x', 11)}</button></span>`).join('')}</div>` : '';
const barClick = (e, draw) => {
  const off = e.target.closest('[data-off]')?.dataset.off, v = e.target.closest('.kbar [data-v]')?.dataset.v;
  if (off) { drop(off); if (view === off) view = null; draw(); return true }
  if (v != null) { view = v || null; draw(); return true }
  return false;
};

function list(page, top, draw) {
  const {esc, I, $, cfg} = A, grid = cfg.kview !== 'list';
  const cards = () => { const L = all().filter(c => (c.name + ' ' + from(c)).toLowerCase().includes(hunt.toLowerCase())); return L.length ? `<div class="card ${grid ? 'gridv' : 'listv'}">${L.map(c => `<div class="srv" tabindex="0" role="button" data-id="${esc(c.id)}" aria-label="${esc(c.name)}. Double-click to connect"><i class="ic">${I('node', 14, open.has(c.id) ? 'var(--ok)' : '')}</i><span title="${esc(from(c))}"><b>${esc(c.name)}</b><small>${esc(from(c))}</small></span><small class="now kon">${open.has(c.id) ? 'Connected' : ''}</small><button class="btn" data-e aria-label="Edit ${esc(c.name)}" title="Edit">${I('color', 13)}</button>${open.has(c.id) ? `<button class="btn" data-d title="Disconnect" aria-label="Disconnect ${esc(c.name)}">${I('x', 13)}</button>` : ''}<button class="btn main" data-c title="${open.has(c.id) ? 'Open' : 'Connect'}" aria-label="Connect to ${esc(c.name)}">${I('go', 13)}</button></div>`).join('')}</div>` : `<p class="note">${all().length ? 'Nothing found.' : 'No clusters yet. Add a kubeconfig, or pick a server that can run kubectl.'}</p>` };
  page.innerHTML = top(`<label class="hunt">${I('search', 13)}<input id="kh" placeholder="Search clusters" value="${esc(hunt)}" spellcheck="false" autocapitalize="off" aria-label="Search clusters"></label><div class="seg vw" id="kvw"><button data-v="grid" aria-label="Grid" title="Grid" class="${grid ? 'on' : ''}">${I('list', 13)}</button><button data-v="list" aria-label="List" title="List" class="${grid ? '' : 'on'}">${I('rows', 13)}</button></div><button class="btn main" id="ka">${I('plus', 12)}Add cluster</button>` + bar()) + `<div id="kl">${cards()}</div>`;
  const connect = id => { if (!open.has(id)) open.set(id, {kind: 'pods', ns: '', q: '', sel: null, sort: 'name', dir: 1}); view = id; draw() };
  $('kh').oninput = e => { hunt = e.target.value; $('kl').innerHTML = cards() };
  $('kvw').onclick = e => { const v = e.target.closest('[data-v]')?.dataset.v; if (v) { cfg.kview = v; A.keepCfg(); draw() } };
  $('ka').onclick = () => clusterSheet();
  const id = e => e.target.closest('#kl [data-id]')?.dataset.id;
  page.onclick = e => { if (barClick(e, draw)) return; const c = id(e); if (!c) return; if (e.target.closest('[data-e]')) return clusterSheet(byId(c)); if (e.target.closest('[data-d]')) { drop(c); return draw() } if (e.target.closest('[data-c]')) return connect(c); page.querySelectorAll('#kl .srv').forEach(x => x.classList.toggle('on', x.dataset.id === c)) };
  page.ondblclick = e => { const c = id(e); if (c && !e.target.closest('button')) connect(c) };
  page.onkeydown = e => { const c = id(e); if (c && e.key === 'Enter' && !e.target.closest('button')) connect(c) };
  page.oncontextmenu = e => { const c = id(e); if (!c) return; e.preventDefault(); A.menu(e.clientX, e.clientY, [[open.has(c) ? 'Open' : 'Connect', () => connect(c)], ...open.has(c) ? [['Disconnect', () => { drop(c); draw() }]] : [], '-', ['Edit…', () => clusterSheet(byId(c))], ['Remove…', () => remove(byId(c))]]) };
}

function remove(c) {
  A.sheet(`<h2>Remove ${A.esc(c.name)}?</h2><p>It is removed from your list. The cluster itself is not touched.</p>${A.row(A.cancel, '<button class="btn warn" id="ok">Remove</button>')}`);
  A.$('ok').onclick = async () => { A.closeSheet(); A.D().Clusters = all().filter(x => x.id !== c.id); drop(c.id); pasted.delete(c.id); await A.save('Clusters'); A.lib('kube') };
}

function session(page, top, draw) {
  const {esc, I, $} = A, c = byId(view), s = open.get(view), mine = view;
  let data = [], counts = {}, spaces = [], error = '', loading = false, typed;
  page.innerHTML = top(bar()) + `<div id="kube"><nav class="kside" aria-label="Kinds"></nav><section class="kmain"><div class="ktop"><select class="field" id="kns" aria-label="Namespace"></select><label class="hunt">${I('search', 13)}<input id="kq" placeholder="Filter" value="${esc(s.q)}" spellcheck="false" autocapitalize="off" aria-label="Filter"></label><button class="ib" id="kr" title="Refresh" aria-label="Refresh">${I('ref', 14)}</button></div><div class="ktable" role="table"></div><div class="kfoot"></div></section></div>`;
  const side = page.querySelector('.kside'), table = page.querySelector('.ktable'), foot = page.querySelector('.kfoot');
  const here = () => view === mine && table.isConnected;
  // A shell on this PC is PowerShell: its own quotes, and "~" spelled out.
  const q = s => WIN && c.source && c.source !== 'server' ? String(s).startsWith('~/') ? `"$HOME/${s.slice(2).replace(/["`$]/g, '`$&')}"` : psq(String(s)) : shq(s);
  const flags = () => (c.context ? ` --context ${q(c.context)}` : '') + (c.config && c.source !== 'paste' ? ` --kubeconfig ${q(c.config)}` : '');
  const drawSide = () => side.innerHTML = GROUPS.map(([g, K]) => `<h4>${g}</h4>` + K.map(k => `<button data-k="${k}" class="${k === s.kind ? 'on' : ''}"><span>${KINDS[k][0]}</span><small>${counts[k] ?? ''}</small></button>`).join('')).join('');
  const drawSpaces = () => { $('kns').innerHTML = [['', 'All namespaces'], ...spaces.map(n => [n, n]), ['?', 'Another namespace…']].map(([v, t]) => `<option value="${esc(v)}"${v === s.ns ? ' selected' : ''}>${esc(t)}</option>`).join(''); $('kns').disabled = s.kind === 'nodes' || s.kind === 'namespaces' };
  const rows = () => data.filter(r => (!s.ns || !r.ns || r.ns === s.ns) && Object.values(r).join(' ').toLowerCase().includes(s.q.toLowerCase())).sort(order(s.sort, s.dir));
  const chosen = () => s.sel && rows().find(r => r.name === s.sel.name && r.ns === s.sel.ns);
  const actions = () => [...s.kind === 'pods' ? [['exec', 'Exec shell'], ['logs', 'Logs'], ['follow', 'Follow logs']] : /^(deployments|statefulsets|daemonsets|jobs)$/.test(s.kind) ? [['logs', 'Logs']] : s.kind === 'secrets' ? [['values', 'Show values']] : s.kind === 'configmaps' ? [['values', 'Show data']] : [], ...s.kind === 'events' ? [] : [['describe', 'Describe'], ['yaml', 'YAML']]];
  const drawFoot = () => {
    const r = chosen();
    foot.innerHTML = r ? `<b>${esc(r.ns ? r.ns + '/' : '')}${esc(r.name)}</b>` + actions().map(([a, t], i) => `<button class="btn ${i ? '' : 'main'}" data-a="${a}">${t}</button>`).join('') : `<b style="opacity:.7">${rows().length} of ${data.length} · ${esc(from(c))} · read only</b>`;
  };
  const drawTable = () => {
    if (loading) return;
    const C = KINDS[s.kind][1], list = rows(), at = new Map(data.map((r, i) => [r, i]));
    // One grid for the whole table, so every row's columns line up with the headings.
    table.style.gridTemplateColumns = error ? '' : C.map(x => x[2]).join(' ');
    table.innerHTML = error ? `<p style="padding:0 12px">${esc(error)}</p>` : `<div class="kr head">${C.map(x => `<button data-s="${x[1]}" title="Sort">${x[0]}${s.sort === x[1] ? s.dir > 0 ? ' ▴' : ' ▾' : ''}</button>`).join('')}</div>` + (list.slice(0, MOST).map(r => `<div class="kr ${s.sel && s.sel.name === r.name && s.sel.ns === r.ns ? 'on' : ''}" tabindex="0" role="row" data-i="${at.get(r)}">${C.map(x => `<span title="${esc(r[x[1]])}"${x[1] === 'status' || s.kind === 'events' && x[1] === 'type' ? ` style="color:${tone(r[x[1]])}"` : ''}>${esc(r[x[1]])}</span>`).join('')}</div>`).join('') || '<p style="padding:0 12px">Nothing here.</p>') + (list.length > MOST ? `<p style="padding:0 12px">Showing ${MOST} of ${list.length}. Filter or choose a namespace to see the rest.</p>` : '');
    drawFoot();
  };
  let latest = 0, looked = 0;
  const load = async () => {
    const seq = ++latest;
    const want = s.kind; error = ''; data = []; loading = true; table.innerHTML = '<p style="padding:0 12px">Reading…</p>'; foot.innerHTML = ''; drawSide();
    // The counts come after the list: asking for both at once logged in twice and asked for the password twice.
    const ask = kind => A.api('kube', {cluster: mine, kind, ns: s.ns, config: text(mine)}), stale = () => !here() || seq !== latest;
    // Say where it is reading from and for how long, so a slow cluster does not look frozen.
    drawSpaces(); const t0 = Date.now(), at = c.source === 'file' || c.source === 'paste' ? 'the cluster' : host(c)?.name ?? 'the server', tick = setInterval(() => { if (!loading || stale()) return clearInterval(tick); const n = Math.round((Date.now() - t0) / 1000); if (n > 2 && table.firstElementChild) table.firstElementChild.textContent = `Reading from ${at}… ${n} s${n > 15 ? '. Still waiting: a large cluster or a slow network can take a minute.' : ''}` }, 1000);
    let failed = null; try { const d = await ask(want); if (stale() || want !== s.kind) return; data = d } catch (e) { if (stale()) return; failed = e; error = String(e); data = [] }
    loading = false; drawSide(); drawTable();
    if (failed && !/more than Hatch can show/.test(error)) return drawSpaces();
    try { const info = await ask('overview'); if (stale()) return; counts = info.counts; spaces = info.namespaces } catch { if (stale()) return }
    loading = false;
    drawSide(); drawSpaces(); drawTable();
  };
  const run = async (what, r) => {
    const where = `${r.ns ? `-n ${shq(r.ns)}` : ''}${flags()}`, target = s.kind === 'pods' ? shq(r.name) : `${s.kind.replace(/s$/, '')}/${shq(r.name)}`;
    // A shell and followed logs need a terminal: on the cluster's server, or on this Mac.
    const paste = c.source === 'paste', kube = paste ? text(mine) : undefined;
    const pc = WIN && c.source && c.source !== 'server';
    if ((what === 'exec' || what === 'follow') && paste && !kube) return A.toast('Hatch does not keep pasted kubeconfigs. Edit this cluster and paste it again');
    if (what === 'exec' || what === 'follow') { const there = c.source === 'server' || !c.source, own = paste ? pc ? ' --kubeconfig "$env:HATCH_KUBECONFIG"' : ' --kubeconfig "$HATCH_KUBECONFIG"' : '', kubectl = pc ? 'kubectl' : '$(command -v kubectl >/dev/null || echo k3s) kubectl', kc = there && !where.includes('--kubeconfig') ? '[ -r ~/.kube/config ] || for f in /etc/kubernetes/admin.conf /etc/rancher/k3s/k3s.yaml; do [ -r $f ] && export KUBECONFIG=${KUBECONFIG:-$f} && break; done; PATH=$PATH:/usr/local/bin:/snap/bin ' : ''; return A.connect(there ? c.host : A.LOCAL.id, {name: r.name, kube, again: true, run: 'clear; ' + kc + (what === 'exec' ? `${kubectl} exec -it ${target} ${where}${own} -- sh` : `${kubectl} logs -f --tail=100 ${target} ${where}${own}`)}) }
    const kind = s.kind, mineNow = ++looked, gone = () => !here() || kind !== s.kind || mineNow !== looked;
    let out; try { out = await A.api('kube_text', {cluster: mine, what, kind, ns: r.ns ?? '', name: r.name, config: text(mine)}) } catch (e) { return gone() || A.toast(e) }
    if (gone()) return; // left while it was loading
    if (what === 'values') return values(r, out, kind);
    A.sheet(`<h2>${{logs: 'Logs', describe: 'Describe', yaml: 'YAML'}[what]} · ${esc(r.name)}</h2><pre id="kout">${esc(out)}</pre>${A.row('<button class="btn" id="cp">Copy all</button>', '<span></span>', '<button class="btn main" data-shut>Close</button>')}`, {wide: true});
    $('cp').onclick = () => copy(out);
    if (what === 'logs') $('kout').scrollTop = 1e6;
  };
  // A secret's values stay covered until you ask for one.
  const values = (r, V, kind) => {
    const secret = kind === 'secrets';
    A.sheet(`<h2>${esc(r.name)}</h2><p>${secret ? 'Read from the cluster now. Never saved by Hatch.' : 'Data in this ConfigMap.'}</p><div class="kvals">${V.map((v, i) => `<div data-i="${i}"><b>${esc(v.key)}</b><code>${secret ? '••••••••' : esc(v.value)}</code>${secret ? '<button class="btn" data-show>Show</button>' : ''}<button class="btn" data-cp>Copy</button></div>`).join('')}</div>${A.row('<span></span>', '<button class="btn main" data-shut>Close</button>')}`, {wide: true});
    document.querySelector('.kvals').onclick = e => { const i = e.target.closest('[data-i]')?.dataset.i; if (i == null) return; if (e.target.closest('[data-cp]')) return copy(V[i].value); if (e.target.closest('[data-show]')) { const code = e.target.closest('[data-i]').querySelector('code'), shown = e.target.textContent === 'Hide'; code.textContent = shown ? '••••••••' : V[i].value; e.target.textContent = shown ? 'Show' : 'Hide' } };
  };
  const pickRow = el => { const r = data[+el.dataset.i]; s.sel = {name: r.name, ns: r.ns}; table.querySelectorAll('.kr').forEach(x => x.classList.toggle('on', x === el)); drawFoot() };
  page.onclick = e => { barClick(e, draw) };
  page.ondblclick = page.onkeydown = page.oncontextmenu = null;
  side.onclick = e => { const k = e.target.closest('[data-k]')?.dataset.k; if (k) { s.kind = k; s.sel = null; s.sort = k === 'events' ? 'age' : 'name'; s.dir = 1; load() } };
  const pickSpace = n => { s.ns = n; s.sel = null; load() };
  $('kns').onchange = e => {
    if (e.target.value !== '?') return pickSpace(e.target.value);
    drawSpaces(); A.sheet(`<h2>Namespace</h2><input class="field" id="kn" placeholder="Its name" spellcheck="false" autocapitalize="off" autofocus aria-label="Namespace">${A.row(A.cancel, '<button class="btn main" id="ok">Show</button>')}`);
    $('ok').onclick = () => { const n = $('kn').value.trim(); if (!n) return; A.closeSheet(); if (here()) pickSpace(n) };
  };
  $('kq').oninput = e => { s.q = e.target.value; clearTimeout(typed); if (data.length < MOST) return drawTable(); typed = setTimeout(() => here() && drawTable(), 150) };
  $('kr').onclick = load;
  table.onclick = e => { const h = e.target.closest('[data-s]')?.dataset.s; if (h) { s.dir = s.sort === h ? -s.dir : 1; s.sort = h; return drawTable() } const el = e.target.closest('[data-i]'); if (el) pickRow(el) };
  table.ondblclick = e => { const el = e.target.closest('[data-i]'); if (el && actions().length) { pickRow(el); run(actions()[0][0], chosen()) } };
  table.onkeydown = e => { const el = e.target.closest('[data-i]'); if (!el) return; if (e.key === 'Enter' && actions().length) { e.preventDefault(); pickRow(el); run(s.kind === 'pods' ? 'describe' : actions()[0][0], chosen()) } if (/^Arrow(Up|Down)$/.test(e.key)) { e.preventDefault(); const n = e.key === 'ArrowDown' ? el.nextElementSibling : el.previousElementSibling; if (n?.dataset.i) { n.focus(); pickRow(n) } } };
  table.oncontextmenu = e => { const el = e.target.closest('[data-i]'); if (!el) return; e.preventDefault(); pickRow(el); const r = chosen(); A.menu(e.clientX, e.clientY, [...actions().map(([a, t]) => [t, () => run(a, r)]), ['Copy name', () => copy(r.name)]]) };
  foot.onclick = e => { const a = e.target.closest('[data-a]')?.dataset.a; if (a) run(a, chosen()) };
  drawSide(); load();
}

// Only the name of each entry in the list: tools put their own "name" deeper inside one.
const contexts = text => {
  try { return (JSON.parse(text).contexts ?? []).map(c => c.name).filter(Boolean) } catch {}
  const block = /(^|\n)contexts:[ \t]*(?:#[^\n]*)?\n([\s\S]*?)(?=\n[A-Za-z-]+:|$)/.exec(text)?.[2] ?? '', out = []; let at = null;
  for (const l of block.split('\n')) { const item = /^(\s*)-(\s+)/.exec(l); if (item && at == null) at = item[1].length + 1 + item[2].length; const m = /^(\s*(?:-\s+)?)name:\s*(?:"([^"]*)"|'([^']*)'|([^\s#"']+))/.exec(l); if (m && m[1].length === at) out.push(m[2] ?? m[3] ?? m[4]) }
  return out };

function clusterSheet(c = {}) {
  const {D, esc, $, row, cancel} = A;
  let source = c.source ?? (c.id ? 'server' : 'paste');
  const f = (id, label, v, ph) => `<label>${label}<input class="field" id="${id}" value="${esc(v)}" placeholder="${ph}" spellcheck="false" autocapitalize="off" autocorrect="off"></label>`;
  A.sheet(`<h2>${c.id ? 'Edit' : 'Add'} cluster</h2><div class="form kform"><div class="seg" id="ks">${[['file', 'File'], ['paste', 'Paste'], ['server', 'Server']].map(([v, t]) => `<button type="button" data-v="${v}">${t}</button>`).join('')}</div>${f('cn', 'Name', c.name, 'Empty: the context name')}<div data-for="file">${f('cf', 'Kubeconfig file path', c.source === 'paste' ? '' : c.config, '~/.kube/config')}</div><div data-for="paste"><label>Kubeconfig<textarea class="field cmds" id="cp2" rows="6" placeholder="Paste the whole file" spellcheck="false" autocapitalize="off" autocorrect="off">${esc(pasted.get(c.id) ?? '')}</textarea></label></div><div data-for="server"><label>Run kubectl on<select class="field" id="ch">${D().Hosts.filter(h => h.proto !== 'telnet').map(h => `<option value="${esc(h.id)}"${c.host === h.id ? ' selected' : ''}>${esc(h.name)}</option>`).join('')}</select></label></div>${f('cc', 'Context', c.context, 'Empty: the current context')}</div><p class="tip" id="kt"></p>${row('<span></span>', cancel, '<button class="btn main" id="ok">Save</button>')}`);
  const show = () => { for (const x of document.querySelectorAll('#sheet [data-for]')) x.hidden = x.dataset.for !== source; for (const b of $('ks').children) b.classList.toggle('on', b.dataset.v === source); $('kt').textContent = {file: 'Hatch remembers the path only. The keys stay in that file.', paste: 'A pasted kubeconfig is kept until you quit. It goes into a private file only while a pod shell or live log is open.', server: 'kubectl runs on that server, through its jump host if it has one. Your kubeconfig stays there.'}[source] };
  $('ks').onclick = e => { const v = e.target.closest('[data-v]')?.dataset.v; if (v) { source = v; show() } };
  show();
  $('ok').onclick = async () => {
    const name = $('cn').value.trim(), context = $('cc').value.trim(), text = $('cp2').value.trim();
    const found = source === 'paste' ? contexts(text) : [];
    if (source === 'paste' && !found.length) return A.toast('No contexts found. Paste the whole kubeconfig file');
    const names = source === 'paste' && !context ? found : [context];
    if (name && all().some(x => x.id !== c.id && x.name.toLowerCase() === name.toLowerCase())) return A.toast('That name is taken');
    const taken = new Set(all().filter(x => x.id !== c.id).map(x => x.name.toLowerCase()));
    const made = names.map((ctx, i) => ({id: i === 0 && c.id || crypto.randomUUID().slice(0, 8), source, name: names.length > 1 ? (name ? `${name} ${ctx}` : ctx) : name || ctx || (source === 'server' ? D().Hosts.find(h => h.id === $('ch').value)?.name : 'cluster'), context: ctx, host: source === 'server' ? $('ch').value : '', config: source === 'file' ? $('cf').value.trim() || '~/.kube/config' : ''}));
    if (source === 'paste') for (const m of made) pasted.set(m.id, text);
    const same = c.id && made.length === 1 && ['source', 'context', 'host', 'config'].every(k => (c[k] ?? '') === (made[0][k] ?? '')) && !(source === 'paste' && text);
    // A name made from the context gets a number when another cluster has it.
    for (const m of made) { let n = m.name, i = 2; while (taken.has(n.toLowerCase())) n = `${m.name} ${i++}`; m.name = n; taken.add(n.toLowerCase()) }
    A.closeSheet(); D().Clusters = c.id && made.length === 1 ? all().map(x => x.id === c.id ? made[0] : x) : [...all().filter(x => !made.some(m => m.id === x.id)), ...made]; await A.save('Clusters');
    if (!same) for (const m of made) drop(m.id);
    A.lib('kube'); A.toast(made.length > 1 ? `Added ${made.length} clusters` : c.id ? `Saved ${made[0].name}` : `Added ${made[0].name}`);
  };
}
