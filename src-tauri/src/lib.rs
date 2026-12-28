//! The whole app behind one function: `Core::call`. The window and the test page both use it.
mod extras;
mod files;
mod hostkeys;
mod kube;
mod logs;
mod merge;
mod secrets;
mod shellfs;
mod ssh;
mod store;
mod telnet;
mod term;
mod tunnels;
mod update;
mod views;

use anyhow::{Context, Result, anyhow, bail};
use serde_json::{Value as V, json};
use std::{collections::HashMap, path::PathBuf, sync::{Arc, Mutex, atomic::{AtomicU64, Ordering::Relaxed}}};
use tokio::sync::oneshot;

/// Sends to the interface. Pane number 0 carries events as JSON, other numbers carry terminal output.
pub type Emit = Arc<dyn Fn(u32, &[u8]) + Send + Sync>;
pub struct Core {
    pub(crate) emit: Mutex<Emit>,
    pub(crate) home: PathBuf,
    pub(crate) data: PathBuf,
    pub(crate) logging: Mutex<std::collections::HashSet<String>>, // logs being written
    pub(crate) kube: Mutex<HashMap<String, Arc<ssh::Conn>>>, // the connections of connected clusters
    pub(crate) store: Mutex<store::Store>,
    awake: Mutex<Option<std::process::Child>>, // keeps the Mac from sleeping while a command runs
    pub(crate) panes: Mutex<HashMap<u32, term::Pane>>,
    pub(crate) conns: tokio::sync::Mutex<HashMap<String, Arc<tokio::sync::Mutex<Option<Arc<ssh::Conn>>>>>>,
    pub(crate) tunnels: tokio::sync::Mutex<HashMap<String, tunnels::Running>>,
    pub(crate) turns: Mutex<HashMap<String, u64>>, // how often each tunnel was switched
    pub(crate) stops: Mutex<std::collections::HashSet<u64>>, // transfers asked to stop
    opening: Mutex<std::collections::HashMap<u32, Arc<tokio::sync::Notify>>>, // terminals and file sessions still connecting
    pub(crate) parts: Mutex<Vec<(String, bool, String)>>, // half uploads a lost connection left behind: host, as root, path
    pub(crate) halves: Mutex<HashMap<String, files::Half>>, // cut transfers that can carry on
    pub(crate) views: Mutex<HashMap<u32, views::View>>, // terminals shown in a window of their own
    pub(crate) typed: Mutex<HashMap<String, String>>, // login passwords of this run, for a second connection
    asks: Mutex<HashMap<u64, oneshot::Sender<V>>>,
    next: AtomicU64,
}
pub(crate) fn nonce() -> String { use std::io::Read; let mut b = [0u8; 12]; std::fs::File::open("/dev/urandom").and_then(|mut f| f.read_exact(&mut b)).expect("random numbers"); b.iter().map(|x| format!("{x:02x}")).collect() }
pub(crate) fn s<'a>(a: &'a V, k: &str) -> &'a str { a[k].as_str().unwrap_or("") }
pub(crate) fn lock<T>(m: &Mutex<T>) -> std::sync::MutexGuard<'_, T> { m.lock().unwrap_or_else(|e| e.into_inner()) }

/// What the window gets: saved passwords stay here, it only learns that one exists. A login says it has a key or
/// passphrase only while that is true.
fn shown(mut v: V) -> V {
    for sheet in ["Hosts", "Logins"] { for r in v[sheet].as_array_mut().into_iter().flatten() { let Some(m) = r.as_object_mut() else { continue };
        let pw = m.remove("password"); m.retain(|k, _| !k.starts_with("password "));
        if pw.is_some_and(|p| p != "") { m.insert("pw".into(), json!("yes")); } else { m.remove("pw"); } } }
    for l in v["Logins"].as_array_mut().into_iter().flatten() {
        let id = s(l, "id").to_string(); let Some(m) = l.as_object_mut() else { continue };
        if !secrets::held(&format!("login:{id}:phrase")) { m.remove("phrase"); }
        if m.get("kind").is_some_and(|x| x == "text") && !secrets::held(&format!("login:{id}:key")) { m.insert("gone".into(), json!("yes")); } else { m.remove("gone"); }
    }
    v
}

impl Core {
    /// "caffeinate" ends by itself with the app, and after two hours whatever happens.
    fn awake(&self, on: bool) {
        let mut a = lock(&self.awake);
        if let Some(mut c) = a.take() { let _ = c.kill(); let _ = c.wait(); }
        if on && cfg!(target_os = "macos") { *a = std::process::Command::new("/usr/bin/caffeinate").args(["-i", "-t", "7200", "-w", &std::process::id().to_string()]).spawn().ok(); }
    }
    pub fn new(home: PathBuf, data: PathBuf, emit: Emit) -> Result<Arc<Core>> {
        term::forget_keys(&data);
        let core = Arc::new(Core { emit: Mutex::new(emit), home, store: Mutex::new(store::Store::open(data.join("hosts.xlsx"))?), data, logging: Default::default(), awake: Default::default(), kube: Default::default(), panes: Default::default(), conns: Default::default(), tunnels: Default::default(), typed: Default::default(), parts: Default::default(), halves: Default::default(), views: Default::default(), stops: Default::default(), opening: Default::default(), turns: Default::default(), asks: Default::default(), next: AtomicU64::new(1) }); logs::prune(&core); Ok(core)
    }
    pub fn set_emit(&self, e: Emit) { *lock(&self.emit) = e }
    pub(crate) fn send(&self, pane: u32, b: &[u8]) { let e = lock(&self.emit).clone(); if pane == 0 { e(pane, b) } else { self.show(pane, b, &e) } }
    pub(crate) fn event(&self, v: V) { self.send(0, v.to_string().as_bytes()) }
    /// Shows a question in the window and waits. None means Cancel.
    pub(crate) async fn ask(&self, v: V) -> Option<V> { self.ask_while(v, || false).await.unwrap_or(None) }
    /// The same, but the question is taken away as soon as `gone` is true. Err means that happened.
    pub(crate) async fn ask_while(&self, mut v: V, gone: impl Fn() -> bool) -> Result<Option<V>, ()> {
        let n = self.next.fetch_add(1, Relaxed); let (tx, rx) = oneshot::channel(); lock(&self.asks).insert(n, tx);
        v["ev"] = json!("ask"); v["n"] = json!(n); self.event(v); tokio::pin!(rx);
        // Whoever stops waiting takes the question off the screen.
        struct Gone<'a>(&'a Core, u64); impl Drop for Gone<'_> { fn drop(&mut self) { if lock(&self.0.asks).remove(&self.1).is_some() { self.0.event(json!({"ev":"unask","n":self.1})) } } }
        let _gone = Gone(self, n);
        loop { tokio::select! {
            a = &mut rx => return Ok(a.ok().filter(|v| !v.is_null())),
            _ = tokio::time::sleep(std::time::Duration::from_millis(300)) => if gone() { lock(&self.asks).remove(&n); self.event(json!({"ev":"unask","n":n})); return Err(()) }
        } }
    }
    pub(crate) fn setting(&self, k: &str) -> String { lock(&self.store).rows("Settings").iter().find(|r| r["id"] == k).and_then(|r| r.get("value").cloned()).unwrap_or_default() }
    /// Keeps a password typed at the question, when asked to. A server that is not in the list has nowhere to keep it.
    pub(crate) fn remember(&self, host: &str, password: &str) {
        let mut st = lock(&self.store); let mut rows = st.rows("Hosts"); let Some(r) = rows.iter_mut().find(|r| r["id"] == host) else { return };
        r.insert("password".into(), password.into()); let rows: Vec<V> = rows.into_iter().map(|r| json!(r)).collect(); let _ = st.put("Hosts", &rows);
    }
    pub(crate) fn host(&self, id: &str) -> Result<ssh::Host> {
        // Typed into the search box: "quick:user@address:port". It is used like a saved server but never saved.
        if let Some(t) = id.strip_prefix("quick:") { return Ok(ssh::resolve(self, &ssh::typed_row(id, t))) }
        let r = lock(&self.store).rows("Hosts").into_iter().find(|r| r["id"] == id); r.map(|r| ssh::resolve(self, &r)).ok_or_else(|| anyhow!("That server is no longer in the list")) }
    /// The app is closing: no kubeconfig stays on disk.
    pub fn quitting(&self) { term::forget_keys(&self.data);
        for (k, v) in lock(&self.halves).drain() { if k.starts_with("d\0") && let Some(p) = v.part { let _ = std::fs::remove_file(p); } } }
    /// Number of open terminals, for the question before quitting.
    pub fn live(&self) -> usize { lock(&self.panes).len() }

    /// Typing must stay in order, so these three never wait.
    pub fn fast(&self, cmd: &str, a: &V) {
        // Typed in a terminal's own window. The main window handles it, as if it were typed there.
        if cmd == "pop_input" { return self.event(json!({"ev":"popinput","id":a["id"],"d":a["d"]})) }
        let id = a["id"].as_u64().unwrap_or(0) as u32; let p = lock(&self.panes); let Some(p) = p.get(&id) else { return };
        match cmd { "input" => p.input(s(a, "d").as_bytes().to_vec()), "size" => p.size(a["cols"].as_u64().unwrap_or(80) as u16, a["rows"].as_u64().unwrap_or(24) as u16), "ack" => p.ack(a["n"].as_u64().unwrap_or(0) as usize), _ => {} }
    }
    pub async fn call(self: &Arc<Self>, cmd: &str, a: V) -> Result<V> {
        let id = a["id"].as_u64().unwrap_or(0) as u32;
        match cmd {
            "init" => { let r = lock(&self.store).refresh(); let mut v = shown(lock(&self.store).json()); v["home"] = json!(self.home); v["me"] = json!(std::env::var("USER").unwrap_or_default()); v["file"] = json!(lock(&self.store).path); v["version"] = json!(env!("CARGO_PKG_VERSION")); v["keychain"] = json!(!cfg!(target_os = "macos") || cfg!(feature = "keychain")); if let Err(e) = r { v["trouble"] = json!(e.to_string()) } else if let Some(n) = lock(&self.store).note.take() { v["trouble"] = json!(n) } v["up"] = json!(self.tunnels.lock().await.keys().collect::<Vec<_>>()); Ok(v) }
            "save" => { let (n, rows) = (s(&a, "sheet").to_string(), a["rows"].as_array().context("no rows")?.clone()); let mut st = lock(&self.store); st.put(&n, &rows)?; Ok(shown(st.json())) }
            "answer" => { if let Some(t) = lock(&self.asks).remove(&a["n"].as_u64().unwrap_or(0)) { let _ = t.send(a["value"].clone()); } Ok(V::Null) }
            "forget" => { lock(&self.typed).remove(s(&a, "host")); self.remember(s(&a, "host"), ""); for k in ["password", "sudo"] { secrets::delete(format!("{}:{k}", s(&a, "host"))).await } Ok(V::Null) }
            "login" => ssh::keep_login(&a).await,
            "lock" => { secrets::lock(); lock(&self.typed).clear(); Ok(V::Null) }
            "import" => { let c = self.clone(); tokio::task::spawn_blocking(move || ssh::import(&c)).await? }
            "open" if a["files"] == true => { let stop = Arc::new(tokio::sync::Notify::new()); lock(&self.opening).insert(id, stop.clone());
                let r = tokio::select! { r = term::files(self, id, s(&a, "host")) => r, _ = stop.notified() => { ssh::release(self, s(&a, "host")).await; Err(anyhow::anyhow!("Closed")) } };
                lock(&self.opening).remove(&id); r }
            "open" => { let stop = Arc::new(tokio::sync::Notify::new()); lock(&self.opening).insert(id, stop.clone());
                let r = tokio::select! { r = term::open(self, id, s(&a, "host"), a["cols"].as_u64().unwrap_or(80) as u16, a["rows"].as_u64().unwrap_or(24) as u16, s(&a, "run"), s(&a, "kube")) => r, _ = stop.notified() => { ssh::release(self, s(&a, "host")).await; Err(anyhow::anyhow!("Closed")) } };
                lock(&self.opening).remove(&id); r }
            "kube" => kube::rows(self, &a).await,
            "kube_text" => kube::text(self, &a).await,
            "kube_close" => kube::close(self, s(&a, "cluster")).await,
            "version" => Ok(json!(env!("CARGO_PKG_VERSION"))),
            "update_check" => update::check().await,
            "update_install" => update::install(self).await,
            "logs" => Ok(logs::list(self)),
            "log_find" => logs::find(self, s(&a, "q")),
            "link" => tunnels::link(self, s(&a, "host"), s(&a, "url")).await,
            "unlink" => { tunnels::unlink(self, s(&a, "host")).await; Ok(V::Null) }
            "awake" => { self.awake(a["on"].as_bool().unwrap_or(false)); Ok(V::Null) }
            "log_read" => logs::read(self, s(&a, "id")),
            "log_drop" => logs::drop_logs(self, s(&a, "id")),
            "clipboard" => extras::clipboard().await,
            "save_output" => extras::save_output(self, &a).await,
            "keygen" => extras::keygen(self, &a).await,
            "close" => { if let Some(stop) = lock(&self.opening).remove(&id) { stop.notify_one() } term::close(self, id).await; Ok(V::Null) }
            "root" => term::root(self, id).await,
            "cwd" => Ok(json!(lock(&self.panes).get(&id).and_then(|p| p.cwd()))),
            "many" => ssh::many(self, &a).await,
            "os" => ssh::os(self, s(&a, "host")).await,
            "discard" => { let v: Vec<&str> = a["files"].as_array().context("no files")?.iter().filter_map(|x| x.as_str()).collect(); files::discard(self, s(&a, "host"), &v); Ok(V::Null) }
            "pop" => { self.pop(id)?; Ok(V::Null) }
            "pop_seed" => { self.pop_seed(id, a["seed"].clone())?; Ok(V::Null) }
            "pop_look" => { self.pop_look(id, a["look"].clone()); Ok(V::Null) }
            "pop_leave" => { self.leave(id); Ok(V::Null) }
            "pop_size" => { self.fast("size", &a); self.event(json!({"ev":"popsize","id":id,"cols":a["cols"],"rows":a["rows"]})); Ok(V::Null) }
            "stop" => { lock(&self.stops).insert(a["job"].as_u64().unwrap_or(0)); Ok(V::Null) }
            "tunnel" => tunnels::set(self, s(&a, "tunnel"), a["on"].as_bool().unwrap_or(false)).await,
            "ls" | "read" | "write" | "mkdir" | "rename" | "rm" | "chmod" | "upload" | "download" | "copy" => files::call(self, id, cmd, &a).await,
            _ => bail!("unknown command {cmd}"),
        }
    }
}
