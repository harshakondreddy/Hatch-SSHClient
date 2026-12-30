//! The Kubernetes screen, read only: kubectl runs on a server over SSH, or on this Mac with a kubeconfig file or
//! pasted text. Pasted text goes to kubectl on its input. Only a pod shell or live logs put it in a
//! private file, for as long as that terminal is open.
use crate::{Core, lock, merge::Row, os::{self, Quiet}, s, ssh::{self, Conn, quote}};
use anyhow::{Context, Result, anyhow, bail};
use base64::{Engine, engine::general_purpose::STANDARD};
use russh::ChannelMsg;
use serde::de::{DeserializeSeed, Deserializer, IgnoredAny, MapAccess, SeqAccess, Visitor};
use serde_json::{Value as V, json};
use std::{process::Stdio, sync::Arc, time::{Duration, SystemTime, UNIX_EPOCH}};

const KINDS: [(&str, &str); 14] = [("pods", "pod"), ("deployments", "deployment"), ("statefulsets", "statefulset"), ("daemonsets", "daemonset"), ("jobs", "job"), ("cronjobs", "cronjob"), ("services", "service"), ("ingresses", "ingress"), ("configmaps", "configmap"), ("secrets", "secret"), ("pvcs", "pvc"), ("nodes", "node"), ("namespaces", "namespace"), ("events", "event")];
const BIG: usize = 32 << 20;

/// The name kubectl knows a kind by: it takes "pods" and "nodes", but has no "pvcs".
fn asked(kind: &str) -> &str { if kind == "pvcs" { "persistentvolumeclaims" } else { kind } }

fn cluster(core: &Core, id: &str) -> Result<Row> { lock(&core.store).rows("Clusters").into_iter().find(|r| r["id"] == id).context("That cluster is no longer in the list") }
/// A name as Kubernetes writes them. It goes into a command line, so nothing else is let through.
fn name(t: &str) -> Result<&str> { if t.len() > 253 || t.starts_with('-') || !t.chars().all(|c| c.is_ascii_alphanumeric() || "-._:".contains(c)) { bail!("That name is not valid") } Ok(t) }

/// Runs kubectl with these arguments for a cluster. Some output with an error (one kind you may not read) still counts.
async fn run(core: &Arc<Core>, c: &Row, args: &[&str], text: &str) -> Result<String> {
    let get = |k: &str| c.get(k).map(|x| x.trim()).unwrap_or(""); let (source, context, config) = (get("source"), get("context"), get("config"));
    let mut a: Vec<String> = args.iter().map(|x| x.to_string()).collect(); a.push("--request-timeout=20s".into()); if !context.is_empty() { a.push(format!("--context={context}")) }
    let (out, err, code, at) = if source == "file" || source == "paste" { within(local(core, source, config, &a, text)).await? } else { server(core, get("id"), get("host"), config, &a).await? };
    if code == 127 { bail!("kubectl is not installed on {at}") }
    if code != 0 && (out.trim().is_empty() || out.replace(char::is_whitespace, "").contains("\"items\":[]")) { let e = err.trim(); bail!("{}", if e.is_empty() { format!("kubectl failed on {at} (code {code})") } else { e.chars().take(600).collect() }) }
    Ok(out)
}
const KUBECTL: &str = if cfg!(windows) { "kubectl.exe" } else { "kubectl" };
/// The folder of the kubectl that comes inside the app, so nothing has to be installed.
pub fn inside() -> Option<std::path::PathBuf> { let d = std::env::current_exe().ok()?.parent()?.to_path_buf(); d.join(KUBECTL).is_file().then_some(d) }
/// What to add when the cluster did not answer: what kubectl says alone does not tell what to do.
fn unreachable(err: &str) -> &'static str {
    if !["connection to the server", "Unable to connect", "dial tcp"].iter().any(|x| err.contains(x)) { return "" }
    if ["127.0.0.1", "localhost", "[::1]"].iter().any(|x| err.contains(x)) { return "\n\nThis kubeconfig points to 127.0.0.1, which means the machine it was copied from (k3s does this). Change the server line to that machine's address." }
    if cfg!(windows) { "\n\nThis PC cannot reach the cluster's address. If it is private, connect the VPN it needs." } else { "\n\nThis Mac cannot reach the cluster's address. If it is private, connect the VPN it needs." }
}
async fn local(core: &Core, source: &str, config: &str, a: &[String], text: &str) -> Result<(String, String, u32, String)> {
    use tokio::io::AsyncWriteExt;
    // An app opened from Finder has a short PATH: add where kubectl and its login helpers usually are.
    let base = std::env::var_os("PATH").unwrap_or_else(|| "/usr/bin:/bin".into());
    let more: &[&str] = if cfg!(windows) { &[".krew\\bin"] } else { &[".local/bin", "bin", ".krew/bin", "google-cloud-sdk/bin"] };
    let usual: &[&str] = if cfg!(windows) { &[] } else { &["/opt/homebrew/bin", "/usr/local/bin"] };
    let path = std::env::join_paths(std::env::split_paths(&base).chain(usual.iter().map(Into::into)).chain(more.iter().map(|d| core.home.join(d))))?;
    let kubectl = inside().into_iter().chain(std::env::split_paths(&path)).map(|d| d.join(KUBECTL)).find(|p| p.is_file()).ok_or_else(|| anyhow!("kubectl is not installed on {}", os::HERE))?;
    let mut cmd = tokio::process::Command::new(kubectl); cmd.env("PATH", &path).env("HOME", &core.home).current_dir(&core.home).args(a).stdout(Stdio::piped()).stderr(Stdio::piped()).kill_on_drop(true).quiet();
    let mut _held = None; // a file that goes when this look is over
    if source == "paste" {
        if text.is_empty() { bail!("Hatch does not keep pasted kubeconfigs. Edit this cluster and paste it again") }
        // Windows has no /dev/stdin: a private file, removed as soon as kubectl has answered.
        if cfg!(windows) { let k = crate::term::KeyFile::new(&core.data, text)?; cmd.arg(format!("--kubeconfig={}", k.0.display())).stdin(Stdio::null()); _held = Some(k); }
        else { cmd.arg("--kubeconfig=/dev/stdin").stdin(Stdio::piped()); }
    } else {
        let file = if config.is_empty() { "~/.kube/config" } else { config }; let file = file.strip_prefix("~/").map(|r| core.home.join(r)).unwrap_or_else(|| core.home.join(os::path(file)));
        if !file.is_file() { bail!("There is no kubeconfig at {}", file.display()) }
        cmd.arg(format!("--kubeconfig={}", file.display())).stdin(Stdio::null());
    }
    let mut child = cmd.spawn()?; if let Some(mut i) = child.stdin.take() { let t = text.to_string(); tokio::spawn(async move { let _ = i.write_all(t.as_bytes()).await; }); }
    let o = child.wait_with_output().await?; let mut e = String::from_utf8_lossy(&o.stderr).into_owned(); if !o.status.success() { let e2 = e.trim().lines().last().unwrap_or(""); let more = unreachable(e2); if !more.is_empty() { e = format!("{e2}{more}") } } Ok((owned(o.stdout), e, o.status.code().unwrap_or(1) as u32, os::HERE.into()))
}
/// Only kubectl itself is timed: logging in may be waiting for you.
async fn within<T>(f: impl Future<Output = Result<T>>) -> Result<T> { tokio::time::timeout(Duration::from_secs(60), f).await.map_err(|_| anyhow!("kubectl did not answer in a minute"))? }
/// The output as text without a second copy of it: a large cluster answers with many megabytes.
fn owned(b: Vec<u8>) -> String { String::from_utf8(b).unwrap_or_else(|e| String::from_utf8_lossy(e.as_bytes()).into_owned()) }
/// The connection a connected cluster keeps, so each look does not log in again.
async fn connection(core: &Arc<Core>, id: &str, host: &str) -> Result<Arc<Conn>> {
    if let Some(c) = lock(&core.kube).get(id) && !c.h.is_closed() && c.host.id == host && core.host(host).is_ok_and(|h| crate::ssh::same(&c.host, &h)) { return Ok(c.clone()) }
    let h = core.host(host).map_err(|_| anyhow!("The server of this cluster is no longer in your list"))?;
    let key = format!("kube:{id}"); let turn = lock(&core.turns).get(&key).copied();
    let c = ssh::get(core, &h).await?;
    // Disconnected while still connecting: let it go again.
    if lock(&core.turns).get(&key).copied() != turn { drop(c); ssh::release(core, &h.id).await; bail!("Disconnected") }
    lock(&core.kube).insert(id.into(), c.clone()); Ok(c)
}
async fn server(core: &Arc<Core>, id: &str, host: &str, config: &str, a: &[String]) -> Result<(String, String, u32, String)> {
    static LOOKS: tokio::sync::Semaphore = tokio::sync::Semaphore::const_new(4); // sshd allows ten sessions
    let _turn = LOOKS.acquire().await?;
    let c = connection(core, id, host).await?;
    // kubeadm and k3s keep the admin kubeconfig in their own places, and k3s has kubectl inside itself.
    let mut tail = String::new(); for x in a { tail.push(' '); tail += &quote(x); }
    if !config.is_empty() { tail += &format!(" --kubeconfig={}", match config.strip_prefix("~/") { Some(r) => format!("\"$HOME\"/{}", quote(r)), None => quote(config) }); }
    // An alias or a function of yours is left to run as it is: "timeout" would go past it to the program.
    let line = format!("printf '\\n{MARK}\\n'; printf '\\n{MARK}\\n' >&2; export PATH=\"$PATH:/usr/local/bin:/snap/bin\"; if [ -z \"$KUBECONFIG\" ] && [ ! -r \"$HOME/.kube/config\" ]; then for f in /etc/kubernetes/admin.conf /etc/rancher/k3s/k3s.yaml; do if [ -r \"$f\" ]; then export KUBECONFIG=\"$f\"; break; fi; done; fi; k=kubectl; w=$(command -v kubectl 2>/dev/null); if [ -z \"$w\" ]; then command -v k3s >/dev/null 2>&1 || exit 127; k='k3s kubectl'; w=$(command -v k3s); fi; [ -x \"$w\" ] && command -v timeout >/dev/null 2>&1 && k=\"timeout 60 $k\"; t={}; eval \"$k $t\"; r=$?; printf '\\n{END}%s\\n' $r; printf '\\n{END}%s\\n' $r >&2; exit $r", quote(&tail));
    // Your shell's startup files set what a terminal there has (KUBECONFIG, a proxy, an alias), so kubectl runs inside
    // that shell. Should it not get as far as the mark, a plain shell is used.
    let (mut o, mut e, mut code) = (vec![], vec![], 1);
    for own in [true, false] {
        let cmd = if own { format!("sh -c {}", quote(&format!("s=$SHELL; case $s in */bash|*/zsh) ;; *) s=$(command -v bash || echo sh) ;; esac; exec \"$s\" -lic {} </dev/null", quote(&line)))) } else { format!("sh -c {}", quote(&line)) };
        // A connection that died in sleep or with the VPN is not noticed for two minutes: ask for a channel with a limit.
        let ch = match tokio::time::timeout(Duration::from_secs(10), c.h.channel_open_session()).await { Ok(Ok(ch)) => ch, _ => { lock(&core.kube).remove(id); let n = c.host.name.clone(); drop(c); ssh::release(core, host).await; bail!("{n} does not answer. Check the network or VPN, then press Refresh") } };
        // A server set to become root has its kubectl set up for root.
        let mut ch = if c.host.root { drop(ch); c.as_root(core, &cmd).await? } else { ch.exec(true, cmd).await?; ch };
        (o, e, code) = (vec![], vec![], 1);
        // Startup files that wait for something get 20 seconds to reach the mark. A program they leave running keeps
        // the channel open, so the closing mark ends the wait.
        let start = tokio::time::Instant::now() + Duration::from_secs(20);
        within(async { loop {
            let m = if own && after(&o).is_none() { tokio::time::timeout_at(start, ch.wait()).await.unwrap_or(None) } else { ch.wait().await };
            match m { None => break, Some(ChannelMsg::Data { data }) => { if o.len() + data.len() > BIG { bail!("This cluster answers with more than Hatch can show. Choose one namespace") } o.extend_from_slice(&data) } Some(ChannelMsg::ExtendedData { data, .. }) => { if e.len() < 16384 { e.extend_from_slice(&data) } } Some(ChannelMsg::ExitStatus { exit_status }) => code = exit_status, _ => {} }
            if closing(&o).is_some() && (closing(&e).is_some() || e.len() >= 16384) { break }
        } Ok(()) }).await?;
        if after(&o).is_some() { break }
    }
    if let Some((at, ended)) = closing(&o) { o.truncate(at); code = ended }
    if let Some((at, _)) = closing(&e) { e.truncate(at) }
    let err = &e[after(&e).unwrap_or(0)..];
    let out = match after(&o) { Some(at) => { o.drain(..at); o } None => o };
    Ok((owned(out), String::from_utf8_lossy(err).into_owned(), code, c.host.name.clone()))
}
const MARK: &str = "--hatch-kubectl--";
const END: &str = "--hatch-done--";
/// Where kubectl's output ends, and its exit code. Only the last few lines are looked at.
fn closing(b: &[u8]) -> Option<(usize, u32)> {
    let m = format!("\n{END}"); let from = b.len().saturating_sub(4096); let at = from + b[from..].windows(m.len()).position(|w| w == m.as_bytes())?;
    let rest = &b[at + m.len()..]; let n = rest.iter().position(|c| *c == b'\n')?; Some((at, std::str::from_utf8(&rest[..n]).ok()?.parse().ok()?))
}
/// Where kubectl's own output starts: after what the shell's startup files printed.
fn after(b: &[u8]) -> Option<usize> { let m = format!("\n{MARK}\n"); b.windows(m.len()).position(|w| w == m.as_bytes()).map(|i| i + m.len()) }
/// Lets the connection of a cluster go, when nothing else uses it.
pub async fn close(core: &Arc<Core>, id: &str) -> Result<V> { *lock(&core.turns).entry(format!("kube:{id}")).or_default() += 1; let c = lock(&core.kube).remove(id); if let Some(c) = c { let h = c.host.id.clone(); drop(c); ssh::release(core, &h).await } Ok(V::Null) }

/// Each entry of a list becomes its table line as it is read and is then dropped, so the memory a
/// large cluster needs is not the whole answer unpacked (20,000 pods were about 300 MB, kept).
struct Lines<'a>(&'a str, i64);
impl<'de> DeserializeSeed<'de> for Lines<'_> {
    type Value = Vec<V>;
    fn deserialize<D: Deserializer<'de>>(self, d: D) -> Result<Vec<V>, D::Error> { d.deserialize_any(self) }
}
impl<'de> Visitor<'de> for Lines<'_> {
    type Value = Vec<V>;
    fn expecting(&self, f: &mut std::fmt::Formatter) -> std::fmt::Result { f.write_str("a list from kubectl") }
    fn visit_map<M: MapAccess<'de>>(self, mut m: M) -> Result<Vec<V>, M::Error> {
        let mut rows = vec![];
        while let Some(k) = m.next_key::<String>()? { if k == "items" { rows = m.next_value_seed(Items(self.0, self.1))? } else { m.next_value::<IgnoredAny>()?; } }
        Ok(rows)
    }
}
struct Items<'a>(&'a str, i64);
impl<'de> DeserializeSeed<'de> for Items<'_> {
    type Value = Vec<V>;
    fn deserialize<D: Deserializer<'de>>(self, d: D) -> Result<Vec<V>, D::Error> { d.deserialize_seq(self) }
}
impl<'de> Visitor<'de> for Items<'_> {
    type Value = Vec<V>;
    fn expecting(&self, f: &mut std::fmt::Formatter) -> std::fmt::Result { f.write_str("the entries of a list") }
    fn visit_seq<S: SeqAccess<'de>>(self, mut q: S) -> Result<Vec<V>, S::Error> {
        let mut rows = vec![]; while let Some(x) = q.next_element::<V>()? { rows.push(row(self.0, &x, self.1)) } Ok(rows)
    }
}
fn table(json: &str, kind: &str, now: i64) -> serde_json::Result<Vec<V>> {
    let mut d = serde_json::Deserializer::from_str(json); let rows = Lines(kind, now).deserialize(&mut d)?; d.end()?; Ok(rows)
}
async fn items(core: &Arc<Core>, c: &Row, kind: &str, now: i64, args: &[&str], text: &str) -> Result<Vec<V>> {
    let out = run(core, c, args, text).await?; table(&out, kind, now).context("kubectl gave an answer Hatch cannot read")
}
pub async fn rows(core: &Arc<Core>, a: &V) -> Result<V> {
    let c = cluster(core, s(a, "cluster"))?; let (kind, text) = (s(a, "kind"), s(a, "config"));
    if kind == "overview" { return overview(core, &c, s(a, "ns"), text).await }
    if !KINDS.iter().any(|k| k.0 == kind) { bail!("Unknown kind") }
    let every = !matches!(kind, "nodes" | "namespaces"); let mut args = vec!["get", asked(kind), "-o", "json"]; let ns = name(s(a, "ns"))?;
    if every { if ns.is_empty() { args.push("-A") } else { args.extend(["-n", ns]) } }
    let now = SystemTime::now().duration_since(UNIX_EPOCH).map(|t| t.as_secs() as i64).unwrap_or(0);
    // Someone allowed into one namespace only may not ask for all of them: take the context's own then.
    let mut rows = match items(core, &c, kind, now, &args, text).await { Err(e) if every && ns.is_empty() && e.to_string().contains("orbidden") => { args.retain(|x| *x != "-A"); items(core, &c, kind, now, &args, text).await? } r => r? };
    if kind == "namespaces" { let pods = run(core, &c, &["get", "pods", "-A", "--no-headers", "-o", "custom-columns=NS:.metadata.namespace"], text).await.unwrap_or_default(); for r in &mut rows { let n = pods.lines().filter(|l| l.trim() == s(r, "name")).count(); r["pods"] = json!(n); } }
    Ok(json!(rows))
}
/// The namespaces, and how many of each kind there are (in one namespace when chosen).
async fn overview(core: &Arc<Core>, c: &Row, ns: &str, text: &str) -> Result<V> {
    let all = KINDS.iter().map(|k| asked(k.0)).collect::<Vec<_>>().join(",");
    let ns = name(ns)?; let mut args = vec!["get", &all, "--no-headers", "--ignore-not-found", "-o", "custom-columns=KIND:.kind,NS:.metadata.namespace,NAME:.metadata.name"];
    if ns.is_empty() { args.push("-A") } else { args.extend(["-n", ns]) }
    let out = match run(core, c, &args, text).await { Err(e) if ns.is_empty() && e.to_string().contains("orbidden") => { args.retain(|x| *x != "-A"); run(core, c, &args, text).await? } r => r? };
    let (mut spaces, mut counts) = (vec![], std::collections::BTreeMap::<&str, u64>::new());
    for k in KINDS { counts.insert(k.0, 0); }
    for l in out.lines() { let mut w = l.split_whitespace(); let (Some(kind), Some(space), Some(n)) = (w.next(), w.next(), w.next()) else { continue };
        let kind = kind.to_lowercase(); if kind == "namespace" { spaces.push(n.to_string()) }
        let Some(k) = KINDS.iter().find(|k| k.1 == kind || kind == "persistentvolumeclaim" && k.0 == "pvcs") else { continue };
        if ns.is_empty() || space == "<none>" || space == ns { *counts.get_mut(k.0).unwrap() += 1 } }
    // With one namespace chosen, the others still have to be on the list to switch to.
    if !ns.is_empty() && spaces.len() < 2 { let all = run(core, c, &["get", "namespaces", "--no-headers", "-o", "custom-columns=NAME:.metadata.name"], text).await.unwrap_or_default(); spaces = all.split_whitespace().map(String::from).collect(); }
    for l in out.lines() { if let Some(space) = l.split_whitespace().nth(1) && space != "<none>" && !spaces.iter().any(|x| x == space) { spaces.push(space.to_string()) } }
    if !ns.is_empty() && !spaces.iter().any(|x| x == ns) { spaces.push(ns.to_string()) }
    Ok(json!({"namespaces":spaces,"counts":counts}))
}

/// "41d", "5h", "12m": how long ago a time like 2026-12-24T10:00:00Z was.
fn since(t: &V, now: i64) -> String {
    let Some(at) = t.as_str().and_then(seconds) else { return "-".into() }; let d = (now - at).max(0);
    if d >= 172800 { format!("{}d", d / 86400) } else if d >= 7200 { format!("{}h", d / 3600) } else if d >= 120 { format!("{}m", d / 60) } else { format!("{d}s") }
}
fn seconds(t: &str) -> Option<i64> {
    let n = |a: usize, b: usize| t.get(a..b)?.parse::<i64>().ok();
    let (y, m, d, h, mi, s) = (n(0, 4)?, n(5, 7)?, n(8, 10)?, n(11, 13)?, n(14, 16)?, n(17, 19)?);
    let y = if m <= 2 { y - 1 } else { y }; let era = y.div_euclid(400); let yoe = y - era * 400; let doy = (153 * ((m + 9) % 12) + 2) / 5 + d - 1; let doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
    Some((era * 146097 + doe - 719468) * 86400 + h * 3600 + mi * 60 + s)
}
fn list(v: &V) -> &[V] { v.as_array().map(Vec::as_slice).unwrap_or(&[]) }
fn keys(v: &V) -> impl Iterator<Item = &String> { v.as_object().into_iter().flat_map(|m| m.keys()) }
fn num(v: &V) -> u64 { v.as_u64().unwrap_or(0) }
fn or<'a>(a: &'a str, b: &'a str) -> &'a str { if a.is_empty() { b } else { a } }

/// What kubectl shows in the STATUS column of a pod.
fn pod_status(x: &V) -> String {
    let st = &x["status"];
    if !x["metadata"]["deletionTimestamp"].is_null() { return "Terminating".into() }
    for c in list(&st["initContainerStatuses"]) { let state = &c["state"]; if state["terminated"]["exitCode"] == 0 { continue } let why = or(s(&state["waiting"], "reason"), s(&state["terminated"], "reason")); if !why.is_empty() && why != "PodInitializing" { return format!("Init:{why}") } }
    for c in list(&st["containerStatuses"]) { let state = &c["state"]; let why = or(s(&state["waiting"], "reason"), s(&state["terminated"], "reason")); if !why.is_empty() { return why.into() } }
    or(s(st, "reason"), s(st, "phase")).into()
}
/// One line of the table, with the names the window uses.
fn row(kind: &str, x: &V, now: i64) -> V {
    let (m, sp, st) = (&x["metadata"], &x["spec"], &x["status"]); let age = since(&m["creationTimestamp"], now);
    let mut r = json!({"name":s(m, "name"),"age":age}); if let Some(n) = m["namespace"].as_str() { r["ns"] = json!(n) }
    let mut set = |k: &str, v: V| r[k] = v;
    match kind {
        "pods" => { let c = list(&st["containerStatuses"]); set("ready", json!(format!("{}/{}", c.iter().filter(|c| c["ready"] == true).count(), list(&sp["containers"]).len()))); set("status", json!(pod_status(x))); set("restarts", json!(c.iter().map(|c| num(&c["restartCount"])).sum::<u64>())); set("node", json!(s(sp, "nodeName"))) }
        "deployments" => { set("ready", json!(format!("{}/{}", num(&st["readyReplicas"]), sp["replicas"].as_u64().unwrap_or(1)))); set("updated", json!(num(&st["updatedReplicas"]))); set("available", json!(num(&st["availableReplicas"]))) }
        "statefulsets" => set("ready", json!(format!("{}/{}", num(&st["readyReplicas"]), sp["replicas"].as_u64().unwrap_or(1)))),
        "daemonsets" => { set("desired", json!(num(&st["desiredNumberScheduled"]))); set("ready", json!(num(&st["numberReady"]))) }
        "jobs" => { let done = |t: &str| list(&st["conditions"]).iter().any(|c| c["type"] == t && c["status"] == "True"); set("completions", json!(format!("{}/{}", num(&st["succeeded"]), sp["completions"].as_u64().unwrap_or(1)))); set("status", json!(if done("Complete") { "Complete" } else if done("Failed") { "Failed" } else { "Running" })) }
        "cronjobs" => { set("schedule", json!(s(sp, "schedule"))); set("last", json!(since(&st["lastScheduleTime"], now))) }
        "services" => { set("type", json!(s(sp, "type"))); set("ip", json!(s(sp, "clusterIP"))); set("ports", json!(list(&sp["ports"]).iter().map(|p| format!("{}{}/{}", num(&p["port"]), p["nodePort"].as_u64().map(|n| format!(":{n}")).unwrap_or_default(), or(s(p, "protocol"), "TCP"))).collect::<Vec<_>>().join(","))) }
        "ingresses" => { set("hosts", json!(list(&sp["rules"]).iter().map(|x| or(s(x, "host"), "*")).collect::<Vec<_>>().join(", "))); set("ip", json!(list(&st["loadBalancer"]["ingress"]).iter().map(|x| or(s(x, "ip"), s(x, "hostname"))).collect::<Vec<_>>().join(", "))) }
        "configmaps" => set("keys", json!(keys(&x["data"]).chain(keys(&x["binaryData"])).cloned().collect::<Vec<_>>().join(", "))),
        "secrets" => { set("type", json!(s(x, "type"))); set("keys", json!(keys(&x["data"]).cloned().collect::<Vec<_>>().join(", "))) }
        "pvcs" => { set("status", json!(s(st, "phase"))); set("size", json!(or(s(&st["capacity"], "storage"), s(&sp["resources"]["requests"], "storage")))); set("class", json!(s(sp, "storageClassName"))) }
        "nodes" => { let ready = list(&st["conditions"]).iter().any(|c| c["type"] == "Ready" && c["status"] == "True"); set("status", json!(format!("{}{}", if ready { "Ready" } else { "NotReady" }, if sp["unschedulable"] == true { ",SchedulingDisabled" } else { "" }))); let roles: Vec<&str> = keys(&m["labels"]).filter_map(|k| k.strip_prefix("node-role.kubernetes.io/")).collect(); set("roles", json!(if roles.is_empty() { "worker".into() } else { roles.join(",") })); set("version", json!(s(&st["nodeInfo"], "kubeletVersion"))); set("ip", json!(list(&st["addresses"]).iter().find(|a| a["type"] == "InternalIP").map(|a| s(a, "address")).unwrap_or(""))) }
        "namespaces" => set("status", json!(s(st, "phase"))),
        "events" => { let at = [&x["lastTimestamp"], &x["eventTime"], &m["creationTimestamp"]].into_iter().find(|v| !v.is_null()).cloned().unwrap_or(V::Null); set("age", json!(since(&at, now))); set("type", json!(s(x, "type"))); set("reason", json!(s(x, "reason"))); set("name", json!(format!("{}/{}", s(&x["involvedObject"], "kind").to_lowercase(), s(&x["involvedObject"], "name")))); set("message", json!(s(x, "message"))) }
        _ => {}
    }
    r
}
/// YAML of a secret with the values taken out, the copy kubectl keeps in an annotation included.
fn cover(yaml: &str) -> String {
    let (mut out, mut skip, mut data) = (String::new(), None::<usize>, false);
    for l in yaml.lines() {
        let depth = l.len() - l.trim_start().len(); if let Some(d) = skip { if depth > d || l.trim().is_empty() { continue } skip = None }
        if depth == 0 { data = l.starts_with("data:") || l.starts_with("stringData:") }
        if l.trim_start().starts_with("kubectl.kubernetes.io/last-applied-configuration:") { skip = Some(depth); continue }
        match l.split_once(':') { Some((k, _)) if data && depth > 0 => { out += k; out += ": (hidden. Use Show values)\n"; skip = Some(depth) } _ => { out += l; out.push('\n') } }
    }
    out
}
/// Logs, describe, YAML, or the values of a secret or ConfigMap.
pub async fn text(core: &Arc<Core>, a: &V) -> Result<V> {
    let c = cluster(core, s(a, "cluster"))?; let (what, kind, config) = (s(a, "what"), s(a, "kind"), s(a, "config"));
    let one = KINDS.iter().find(|k| k.0 == kind).map(|k| k.1).context("Unknown kind")?; let (n, ns) = (name(s(a, "name"))?, name(s(a, "ns"))?);
    let mut space = vec![]; if !ns.is_empty() { space = vec!["-n", ns] }
    let target = if one == "pod" { n.to_string() } else { format!("{one}/{n}") };
    let mut args: Vec<&str> = match what {
        "logs" => vec!["logs", "--tail=500", "--all-containers=true", &target],
        "describe" => vec!["describe", one, n],
        "yaml" => vec!["get", one, n, "-o", "yaml"],
        "values" if one == "secret" || one == "configmap" => vec!["get", one, n, "-o", "json"],
        _ => bail!("unknown") };
    args.extend(space);
    let out = run(core, &c, &args, config).await?;
    if what == "values" {
        let v: V = serde_json::from_str(&out).context("kubectl gave an answer Hatch cannot read")?; let secret = one == "secret";
        let mut all = vec![]; for (key, val) in v["data"].as_object().into_iter().flatten() { let t = val.as_str().unwrap_or(""); let value = if secret { match STANDARD.decode(t) { Ok(b) => String::from_utf8(b).unwrap_or_else(|_| "(not text)".into()), Err(_) => t.into() } } else { t.into() }; all.push(json!({"key":key,"value":value})) }
        for key in keys(&v["binaryData"]) { all.push(json!({"key":key,"value":"(binary)"})) }
        return Ok(json!(all))
    }
    Ok(json!(if what == "yaml" && one == "secret" { cover(&out) } else { out }))
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test] fn a_list_becomes_one_line_per_entry() {
        let j = r#"{"apiVersion":"v1","items":[{"metadata":{"name":"a","namespace":"n"},"spec":{"containers":[{}]},"status":{"phase":"Running","containerStatuses":[{"ready":true,"restartCount":2}]}}],"kind":"List","metadata":{}}"#;
        let r = table(j, "pods", 0).unwrap(); assert_eq!(r.len(), 1); assert_eq!((r[0]["name"].as_str(), r[0]["status"].as_str(), r[0]["ready"].as_str(), r[0]["restarts"].as_u64()), (Some("a"), Some("Running"), Some("1/1"), Some(2)));
        assert!(table(r#"{"items":[]}"#, "pods", 0).unwrap().is_empty() && table("{}", "pods", 0).unwrap().is_empty() && table("no", "pods", 0).is_err() && table("{\"items\":[", "pods", 0).is_err());
    }
    #[test] fn reads_times_and_covers_secrets() {
        assert_eq!(seconds("1970-01-02T00:00:01Z"), Some(86401)); assert_eq!(seconds("2026-12-24T00:00:00Z"), Some(1798070400));
        let y = "apiVersion: v1\ndata:\n  password: c2VjcmV0\n  tls.key: |\n    AAAA\nkind: Secret\nmetadata:\n  annotations:\n    kubectl.kubernetes.io/last-applied-configuration: |\n      {\"data\":{\"password\":\"c2VjcmV0\"}}\n  name: x\n";
        let c = cover(y); assert!(!c.contains("c2VjcmV0") && !c.contains("AAAA") && c.contains("password: (hidden") && c.contains("name: x"), "{c}");
        assert!(name("-x").is_err() && name("a b").is_err() && name("web-1.shop").is_ok());
    }
}
#[cfg(test)]
#[path = "unit/kube.rs"]
mod unit;
