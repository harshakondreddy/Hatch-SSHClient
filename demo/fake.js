// Demo only: the made-up answers for what the app will do itself once built.
const host = (group, ip, more = {}) => ({group, icon: 'box', ip, asks: false, state: 'ok', disk: 44, ...more});
const logs = new Map([['old1', {name: 'k8s-master-1', time: 1797700000, text: 'harsha@k8s-master-1:~$ sudo su\nroot@k8s-master-1:/home/harsha# systemctl restart kubelet\nroot@k8s-master-1:/home/harsha# exit\n'}], ['old2', {name: 'db-01', time: 1797400000, text: 'harsha@db-01:~$ df -h\n/dev/sda1   50G   31G   19G  63% /\n'}]]);
const open = new Map();
const plain = s => s.replace(/\x1b\][^\x07]*\x07|\x1b\[[\d;?]*[a-zA-Z~]|\x1b./g, '').replace(/\r\n/g, '\n').replace(/\r/g, '');
export function record(id, name, cfg) {
  if (cfg.logs === 'false') return () => {};
  const x = {name, time: Math.floor(Date.now() / 1000), text: '', open: true}; logs.set('s' + id, x); open.set(id, x);
  return s => { if (x.text.length < 200000) x.text += plain(s) };
}
// Environment variables and agent forwarding, as the pretend shell shows them.
export function extra(s, term, {env, forward}) {
  const vars = Object.fromEntries(env.split('\n').map(l => l.trim().replace(/^export\s+/, '')).filter(l => /^\w+=/.test(l)).map(l => [l.slice(0, l.indexOf('=')), l.slice(l.indexOf('=') + 1)]));
  if (forward) vars.SSH_AUTH_SOCK = '/tmp/ssh-agent.41522';
  const step = s.step.bind(s);
  s.step = line => {
    const words = line.split(/\s+/), say = t => { s.put(t + '\n'); s.ask() };
    if (line === 'env') return say(Object.entries({HOME: s.home, SHELL: '/bin/bash', USER: s.user, ...vars}).map(x => x.join('=')).join('\n'));
    if (line === 'ssh-add -l') return say(forward ? '256 SHA256:3nTq8LxVbR2mYk7sWc1dZp9fHj5gUa0eOi4tQw6yBrE harsha@macbook (ED25519)' : 'Could not open a connection to your authentication agent.');
    if (words[0] === 'kubectl' && (words[1] === 'exec' || words[1] === 'logs' && words.includes('-f'))) {
      const name = words.slice(2).find(w => !w.startsWith('-')) ?? 'pod'; return words[1] === 'exec' ? podShell(s, name) : follow(s, name);
    }
    return step(line.replace(/\$\{?(\w+)\}?/g, (m, k) => vars[k] ?? m));
  };
}
export function podShell(s, pod) {
  let buf = ''; const prompt = () => s.put(`\x1b[36m${pod}\x1b[0m:/app# `);
  const run = c => ({ls: 'app.jar  config  logs  tmp', pwd: '/app', whoami: 'root', hostname: pod, env: `HOSTNAME=${pod}\nKUBERNETES_SERVICE_HOST=10.96.0.1\nSTAGE=lab`, 'cat /etc/os-release': 'PRETTY_NAME="Alpine Linux v3.21"', 'ps': 'PID   USER   COMMAND\n  1   root   java -jar app.jar\n  38  root   sh'})[c] ?? `sh: ${c.split(' ')[0]}: not found (try ls, ps, env, or exit)`;
  const leave = () => { s.app = null; s.ask() };
  s.app = {size() {}, key(d) { for (const c of d.startsWith('\x1b[200~') ? d.slice(6, -6) : d) { if (c === '\r') { s.put('\n'); const l = buf.trim(); buf = ''; if (l === 'exit') return leave(); if (l) s.put(run(l) + '\n'); prompt() } else if (c === '\x7f') { if (buf) { buf = buf.slice(0, -1); s.term.write('\b \b') } } else if (c === '\x04' && !buf) { s.put('exit\n'); return leave() } else if (c === '\x03') { buf = ''; s.put('^C\n'); prompt() } else if (c >= ' ') { buf += c; s.term.write(c) } } }};
  prompt();
}
function follow(s, pod) {
  let n = 0; const L = ['INFO  request GET /health 200 3ms', 'INFO  lease renewed', 'WARN  slow query took 812ms', 'ERROR dial 10.42.3.8:5432 refused', 'INFO  retry ok'];
  const one = () => s.put(`2026-12-24T10:${String(10 + (n / 60 | 0)).padStart(2, '0')}:${String(n % 60).padStart(2, '0')} ${L[n++ % L.length]}\n`);
  for (let i = 0; i < 8; i++) one();
  const t = setInterval(() => { if (!s.live || !s.app) return clearInterval(t); one() }, 1200);
  s.app = {size() {}, key(d) { if (d === '\x03') { clearInterval(t); s.app = null; s.put('^C\n'); s.ask() } }, stop() { clearInterval(t) }};
}

// ---------- Kubernetes
const NSL = ['default', 'kube-system', 'monitoring', 'shop'], NODES = ['k8s-node-1', 'k8s-node-2', 'k8s-master-1'];
const rows = (keys, list) => list.map(v => Object.fromEntries(keys.split(' ').map((k, i) => [k, v[i]])));
const DATA = {
  pods: rows('ns name ready status restarts age node', [['default', 'toolbox', '1/1', 'Running', 0, '12d'], ['kube-system', 'coredns-7c65d6cfc9-4kq2m', '1/1', 'Running', 0, '41d'], ['kube-system', 'coredns-7c65d6cfc9-x8vtd', '1/1', 'Running', 0, '41d'], ['kube-system', 'etcd-k8s-master-1', '1/1', 'Running', 1, '41d'], ['kube-system', 'kube-apiserver-k8s-master-1', '1/1', 'Running', 1, '41d'], ['kube-system', 'kube-proxy-9h2qs', '1/1', 'Running', 0, '41d'], ['monitoring', 'grafana-6d8f9b7c5-nm4tz', '1/1', 'Running', 0, '9d'], ['monitoring', 'prometheus-0', '2/2', 'Running', 0, '9d'], ['shop', 'cart-hh4wd', '0/1', 'Terminating', 0, '3h'], ['shop', 'payments-5b7d9-qz8lm', '0/1', 'ImagePullBackOff', 0, '22m'], ['shop', 'web-2xkqp', '1/1', 'Running', 0, '2d'], ['shop', 'web-9trvn', '0/1', 'CrashLoopBackOff', 14, '2d'], ['shop', 'worker-77c4f-bd2jk', '1/1', 'Running', 2, '6d']].map((p, i) => [...p, NODES[i % 3]])),
  deployments: rows('ns name ready updated available age', [['kube-system', 'coredns', '2/2', 2, 2, '41d'], ['monitoring', 'grafana', '1/1', 1, 1, '9d'], ['shop', 'cart', '0/1', 1, 0, '6d'], ['shop', 'payments', '0/1', 1, 0, '22m'], ['shop', 'web', '1/2', 2, 1, '6d'], ['shop', 'worker', '1/1', 1, 1, '6d']]),
  statefulsets: rows('ns name ready age', [['monitoring', 'prometheus', '1/1', '9d']]),
  daemonsets: rows('ns name desired ready age', [['kube-system', 'kube-proxy', 3, 3, '41d']]),
  jobs: rows('ns name completions status age', [['shop', 'db-migrate', '1/1', 'Complete', '6d'], ['shop', 'report-28991', '0/1', 'Failed', '5h']]),
  cronjobs: rows('ns name schedule last age', [['shop', 'report', '0 */6 * * *', '5h', '6d'], ['default', 'etcd-backup', '30 2 * * *', '11h', '41d']]),
  services: rows('ns name type ip ports age', [['default', 'kubernetes', 'ClusterIP', '10.96.0.1', '443/TCP', '41d'], ['kube-system', 'kube-dns', 'ClusterIP', '10.96.0.10', '53/UDP,53/TCP', '41d'], ['monitoring', 'grafana', 'NodePort', '10.101.4.22', '3000:31300/TCP', '9d'], ['shop', 'cart', 'ClusterIP', '10.99.12.7', '8080/TCP', '6d'], ['shop', 'web', 'LoadBalancer', '10.99.40.3', '80:30080/TCP', '6d']]),
  ingresses: rows('ns name hosts ip age', [['shop', 'web', 'shop.lab.internal', '10.0.0.30', '6d'], ['monitoring', 'grafana', 'grafana.lab.internal', '10.0.0.30', '9d']]),
  configmaps: rows('ns name keys age', [['kube-system', 'coredns', 'Corefile', '41d'], ['shop', 'web-config', 'API_URL, LOG_LEVEL', '6d'], ['monitoring', 'grafana-ini', 'grafana.ini', '9d']]),
  secrets: rows('ns name type keys age', [['shop', 'db-credentials', 'Opaque', 'username, password', '6d'], ['shop', 'web-tls', 'kubernetes.io/tls', 'tls.crt, tls.key', '6d'], ['shop', 'registry', 'kubernetes.io/dockerconfigjson', '.dockerconfigjson', '6d'], ['monitoring', 'grafana-admin', 'Opaque', 'admin-password', '9d']]),
  pvcs: rows('ns name status size class age', [['monitoring', 'data-prometheus-0', 'Bound', '20Gi', 'local-path', '9d'], ['shop', 'uploads', 'Pending', '5Gi', 'nfs', '3h']]),
  nodes: rows('name status roles version ip age', [['k8s-master-1', 'Ready', 'control-plane', 'v1.31.4', '10.0.0.11', '41d'], ['k8s-node-1', 'Ready', 'worker', 'v1.31.4', '10.0.0.12', '41d'], ['k8s-node-2', 'NotReady', 'worker', 'v1.31.4', '10.0.0.13', '41d']]),
  events: rows('ns age type reason name message', [['shop', '2m', 'Warning', 'BackOff', 'pod/web-9trvn', 'Back-off restarting failed container'], ['shop', '4m', 'Warning', 'Failed', 'pod/payments-5b7d9-qz8lm', 'Failed to pull image "shop/payments:2.1": not found'], ['shop', '12m', 'Normal', 'Scheduled', 'pod/payments-5b7d9-qz8lm', 'Assigned to k8s-node-1'], ['default', '1h', 'Normal', 'SuccessfulCreate', 'cronjob/etcd-backup', 'Created job etcd-backup-28992'], ['default', '3h', 'Warning', 'NodeNotReady', 'node/k8s-node-2', 'Node is not ready']]),
};
DATA.namespaces = NSL.map(name => ({name, status: 'Active', pods: DATA.pods.filter(p => p.ns === name).length, age: '41d'}));
const kube = ({kind, ns}) => kind === 'overview' ? {namespaces: NSL, counts: Object.fromEntries(Object.entries(DATA).map(([k, v]) => [k, v.filter(r => !ns || !r.ns || r.ns === ns).length]))} : DATA[kind] ?? [];
const VALUES = {username: 'shop_app', password: 'demo-not-a-real-password', 'admin-password': 'demo-only', 'tls.crt': '-----BEGIN CERTIFICATE----- (demo)', 'tls.key': '(demo key, not real)', '.dockerconfigjson': '{"auths":{}}', API_URL: 'http://cart:8080', LOG_LEVEL: 'info', Corefile: '.:53 { errors; health; kubernetes cluster.local }', 'grafana.ini': '[server] http_port = 3000'};
const kubeText = ({what, ns, name, kind}) => {
  const one = kind.replace(/s$/, ''), r = (DATA[kind] ?? []).find(x => x.name === name && (x.ns ?? '') === ns) ?? {};
  if (what === 'values') return String(r.keys ?? '').split(', ').filter(Boolean).map(key => ({key, value: VALUES[key] ?? 'demo'}));
  if (what === 'logs') return Array.from({length: 60}, (_, i) => `2026-12-24T10:${String(i).padStart(2, '0')}:07 ${['INFO  started', 'INFO  GET /health 200', 'WARN  retrying connection', 'ERROR dial 10.42.3.8:5432 refused', 'INFO  ready'][i % 5]}`).join('\n');
  if (what === 'yaml') return `apiVersion: v1\nkind: ${one}\nmetadata:\n  name: ${name}\n${ns ? `  namespace: ${ns}\n` : ''}  labels:\n    app: ${name.split('-')[0]}\nspec:\n  replicas: 1${kind === 'secrets' ? '\ndata: (values are hidden. Use Show values)' : ''}`;
  return `Name:         ${name}\n${ns ? `Namespace:    ${ns}\n` : ''}Kind:         ${one}\nLabels:       app=${name.split('-')[0]}\nStatus:       ${r.status ?? 'Active'}\n\nEvents:\n  Type     Reason     Age   Message\n  Normal   Scheduled  12m   Assigned to k8s-node-1\n  Warning  BackOff    2m    Back-off restarting failed container`;
};

export const MORE = {
  hosts: {'web-01': host('Web', '10.0.1.21'), 'web-02': host('Web', '10.0.1.22', {disk: 71}), 'db-01': host('Production', '10.0.1.30', {disk: 63, prod: true}), 'old-nas': host('Storage', '10.0.2.5', {noSftp: true, disk: 88}), 'lab-switch': host('Storage', '10.0.2.250')},
  rows: {'lab-switch': {proto: 'telnet', port: '23'}},
  groups: [{name: 'Lab', env: 'STAGE=lab\nEDITOR=vim', forward: true}, {name: 'Production', prod: true}],
  clusters: [{id: 'c1', source: 'server', name: 'lab', host: 'k8s-master-1', context: '', config: ''}, {id: 'c2', source: 'file', name: 'shop-prod', host: '', context: 'shop-prod', config: '~/.kube/prod'}, {id: 'c3', source: 'server', name: 'dr-site', host: 'db-01', context: 'dr', config: ''}],
  closed(id) { const x = open.get(id); if (x) x.open = false },
  commands: D => ({
    clipboard: async () => { const t = await Promise.race([navigator.clipboard?.readText().catch(() => null) ?? null, new Promise(y => setTimeout(y, 400, null))]); return t ?? window.copied ?? '' },
    save_output: ({name}) => `Downloads/${name} (the demo does not write files)`,
    logs: () => [...logs].map(([id, x]) => ({id, name: x.name, time: x.time, size: x.text.length, open: x.open})).reverse(),
    log_read: ({id}) => logs.get(id)?.text ?? '',
    log_drop: ({id}) => { if (id) logs.delete(id); else logs.clear() },
    keygen: ({name, kind, phrase}) => ({file: '~/.ssh/' + name, phrase: !!phrase, public: `ssh-${kind} AAAAC3NzaC1lZDI1NTE5AAAAIDemoOnlyNotARealKey0000000000000000 harsha@macbook`}),
    kube, kube_text: kubeText,
  }),
};
