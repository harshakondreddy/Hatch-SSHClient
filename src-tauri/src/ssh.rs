//! Connections: server identity, login, jump hosts, and one shared connection per server.
use crate::{Core, hostkeys::{self, Verdict}, lock, merge::Row, nonce, os::{self, Quiet}, s, secrets};
use anyhow::{Context, Result, anyhow, bail};
use russh::{client::{self, AuthResult, KeyboardInteractiveAuthResponse as Kbd}, keys::{agent::client::AgentClient, *}, *};
use russh_sftp::client::SftpSession;
use serde_json::{Value as V, json};
use std::{collections::HashMap, mem::ManuallyDrop, path::PathBuf, sync::{Arc, Mutex, Weak, atomic::{AtomicBool, AtomicUsize, Ordering}}, time::{Duration, Instant}};
use tokio::net::TcpStream;

#[derive(Clone, Debug)] pub struct Host { pub id: String, pub name: String, pub addr: String, pub port: u16, pub user: String, pub key: String, pub jump: String, pub root: bool, pub after: String, pub proxy: String, pub login: String, pub pasted: bool, pub password: String, pub env: String, pub forward: bool, pub telnet: bool, pub files: String }
impl From<&Row> for Host { fn from(r: &Row) -> Host { let g = |k: &str| r.get(k).map(|x| x.trim().to_string()).unwrap_or_default();
    Host { id: g("id"), name: g("name"), addr: if g("address").is_empty() { g("name") } else { g("address") }, port: g("port").parse().unwrap_or(if g("proto") == "telnet" { 23 } else { 22 }), user: if g("user").is_empty() { os::user().unwrap_or("root".into()) } else { g("user") }, key: g("key"), jump: g("jump"), root: !g("root").is_empty() && !["no", "false", "0"].contains(&g("root").to_lowercase().as_str()), after: g("after"), proxy: g("proxy"), login: String::new(), pasted: false, password: r.get("password").cloned().unwrap_or_default(), env: g("env"), forward: yes(&g("forward")), telnet: g("proto") == "telnet", files: g("files") } } }
fn yes(v: &str) -> bool { ["yes", "true", "1"].contains(&v.trim().to_lowercase().as_str()) }
/// A row from the list, with the login and jump host that apply to it: its own, or the ones set for every server.
pub fn resolve(core: &Core, r: &Row) -> Host {
    let mut h = Host::from(r); let own = r.get("login").map(|x| x.trim()).unwrap_or("").to_string(); let typed = r.get("user").is_some_and(|u| !u.trim().is_empty());
    // What the server's group sets applies where the server has no setting of its own.
    let group = r.get("group").map(|x| x.trim()).filter(|x| !x.is_empty()).unwrap_or("Servers").to_string(); let g = lock(&core.store).rows("Groups").into_iter().find(|g| g.get("name") == Some(&group)).unwrap_or_default(); let shared = |k: &str| g.get(k).map(|x| x.trim().to_string()).unwrap_or_default();
    h.root |= yes(&shared("root")); h.forward |= yes(&shared("forward")); h.after = [shared("after"), h.after].join("\n").trim().into(); h.env = [shared("env"), h.env].join("\n").trim().into();
    let id = match own.as_str() { "ask" => String::new(), "" => Some(shared("login")).filter(|l| !l.is_empty()).unwrap_or_else(|| core.setting("login")), x => x.into() }; let logins = lock(&core.store).rows("Logins");
    if !id.is_empty() && let Some(l) = logins.iter().find(|l| l["id"] == id) { let g = |k: &str| l.get(k).map(|x| x.trim().to_string()).unwrap_or_default();
        if !own.is_empty() || !typed || h.user == g("user") { if !g("user").is_empty() { h.user = g("user") } if h.password.is_empty() { h.password = l.get("password").cloned().unwrap_or_default() } h.login = id; match g("kind").as_str() { "file" => h.key = g("file"), "text" => { h.pasted = true; h.key.clear() } _ => {} } } }
    if h.jump == "direct" { h.jump.clear() } else if h.jump.is_empty() { let hosts = lock(&core.store).rows("Hosts");
        // The group's jump host, then the one for all servers; never one that leads back to this server.
        for d in [shared("jump"), core.setting("jump")] { if d.is_empty() || d == "direct" { continue } let (mut n, mut own) = (d.clone(), false);
            for _ in 0..6 { if n.is_empty() || n == "direct" { break } if n == h.name { own = true; break } n = hosts.iter().find(|r| r.get("name") == Some(&n)).and_then(|r| r.get("jump").cloned()).unwrap_or_default() }
            if !own { h.jump = d; break } } }
    h
}
/// Saves or removes the key and passphrase of a login. Passwords are a column of its row in the spreadsheet.
pub async fn keep_login(a: &V) -> Result<V> {
    let id = s(a, "id"); if id.is_empty() { bail!("no login") } let slot = |k: &str| format!("login:{id}:{k}");
    if a["drop"] == true { for k in ["password", "key", "phrase"] { secrets::delete(slot(k)).await } return Ok(V::Null) }
    let (key, phrase) = (s(a, "key").trim(), s(a, "phrase")); if !key.is_empty() { let t = format!("{key}\n"); match decode_secret_key(&t, Some(phrase).filter(|p| !p.is_empty())) { Ok(_) => {} Err(keys::Error::KeyIsEncrypted) if phrase.is_empty() => {} Err(_) if key.contains("ENCRYPTED") && phrase.is_empty() => {} Err(e) if !phrase.is_empty() => bail!("The passphrase does not open this key: {e}"), Err(e) => bail!("This key cannot be used: {e}") } secrets::set(slot("key"), t).await? }
    if !phrase.is_empty() { secrets::set(slot("phrase"), phrase.into()).await? } Ok(V::Null)
}

pub type Forwards = Arc<Mutex<HashMap<u32, (String, u16)>>>;
pub struct Conn { coming: AtomicUsize, below: AtomicUsize, _held: Option<Below>, pub no_sftp: [AtomicBool; 2], pub h: ManuallyDrop<client::Handle<Handler>>, pub host: Host, pub sudo: Mutex<Option<String>>, pub sftp: tokio::sync::Mutex<[Option<Arc<SftpSession>>; 2]>, pub forwards: Forwards, pub bash: bool, _via: Option<Arc<Conn>> }
/// A connection going through a jump host, from the moment it starts: the jump host is not closed under it.
pub(crate) struct Below(Arc<Conn>);
impl Below { pub(crate) fn new(via: &Arc<Conn>) -> Below { via.below.fetch_add(1, Ordering::SeqCst); Below(via.clone()) } }
impl Drop for Below { fn drop(&mut self) { self.0.below.fetch_sub(1, Ordering::SeqCst); } }
/// When nobody uses a connection anymore, it says goodbye to the server.
impl Drop for Conn { fn drop(&mut self) { let h = unsafe { ManuallyDrop::take(&mut self.h) }; if let Ok(rt) = tokio::runtime::Handle::try_current() { rt.spawn(async move { let _ = h.disconnect(Disconnect::ByApplication, "", "").await; }); } } }
pub struct Handler { core: Weak<Core>, host: Host, forwards: Forwards, why: Arc<Mutex<Option<String>>>, asking: Arc<std::sync::atomic::AtomicBool> }

/// The line to this computer's ssh-agent.
#[cfg(unix)]
async fn agent_line() -> std::io::Result<tokio::net::UnixStream> { match std::env::var("SSH_AUTH_SOCK") { Ok(p) => tokio::net::UnixStream::connect(p).await, Err(_) => Err(std::io::ErrorKind::NotFound.into()) } }
#[cfg(windows)]
async fn agent_line() -> std::io::Result<tokio::net::windows::named_pipe::NamedPipeClient> {
    let pipe = os::agent_pipe(); let mut tries = 0;
    // All of the pipe's places can be taken for a moment (231).
    loop { match tokio::net::windows::named_pipe::ClientOptions::new().open(&pipe) { Err(e) if e.raw_os_error() == Some(231) && tries < 20 => { tries += 1; tokio::time::sleep(Duration::from_millis(50)).await } r => return r } }
}

fn known_path(c: &Core) -> PathBuf { c.home.join(".ssh/known_hosts") }
/// known_hosts as text. A stray byte must not make the whole file look empty.
fn known_text(c: &Core) -> Result<String> {
    match std::fs::read(known_path(c)) { Ok(b) => Ok(String::from_utf8_lossy(&b).into_owned()), Err(e) if e.kind() == std::io::ErrorKind::NotFound => Ok(String::new()), Err(e) => Err(e).context("Cannot read known_hosts") }
}
fn save_known(c: &Core, h: &Host, k: &PublicKey, replace: bool) -> Result<()> {
    let p = known_path(c); let d = p.parent().unwrap(); if !d.exists() { std::fs::create_dir_all(d)?; #[cfg(unix)] { use std::os::unix::fs::PermissionsExt; std::fs::set_permissions(d, std::fs::Permissions::from_mode(0o700))?; } }
    // A link into a dotfiles folder stays a link, also while its file is not there yet.
    let p = std::fs::canonicalize(&p).or_else(|_| std::fs::read_link(&p).map(|t| d.join(t))).unwrap_or(p);
    if std::fs::metadata(&p).is_ok_and(|m| !m.is_file()) { return Ok(()) } // /dev/null: keys are not to be kept
    let raw = match std::fs::read(&p) { Ok(b) => b, Err(e) if e.kind() == std::io::ErrorKind::NotFound => vec![], Err(e) => return Err(e.into()) };
    let mut lines: Vec<&[u8]> = raw.split_inclusive(|b| *b == b'\n').collect();
    if replace { std::fs::write(p.with_extension("old"), &raw)?; let mut bad = vec![]; loop { let left: String = lines.iter().enumerate().map(|(i, l)| if bad.contains(&i) { "\n".into() } else { String::from_utf8_lossy(l).into_owned() }).collect();
        match hostkeys::check(&left, &h.addr, h.port, k) { Verdict::Changed { line } if !bad.contains(&(line - 1)) => bad.push(line - 1), _ => break } }
        lines = lines.into_iter().enumerate().filter(|(i, _)| !bad.contains(i)).map(|(_, l)| l).collect() }
    let mut t = lines.concat(); if !t.is_empty() && !t.ends_with(b"\n") { t.push(b'\n') }
    let key = k.to_openssh()?; t.extend(format!("{} {}\n", hostkeys::name(&h.addr, h.port), key.split_whitespace().take(2).collect::<Vec<_>>().join(" ")).bytes());
    let tmp = p.with_extension("sshclient-tmp"); std::fs::write(&tmp, t)?; if let Ok(m) = std::fs::metadata(&p) { std::fs::set_permissions(&tmp, m.permissions())?; } std::fs::rename(tmp, p)?; Ok(())
}
impl client::Handler for Handler {
    type Error = anyhow::Error;
    async fn check_server_key(&mut self, k: &PublicKeyOrCertificate) -> Result<bool> {
        let core = self.core.upgrade().context("closing")?; let k = k.public_key(); let text = match known_text(&core) { Ok(t) => t, Err(e) => { *lock(&self.why) = Some(format!("{e:#}")); return Ok(false) } };
        let v = hostkeys::check(&text, &self.host.addr, self.host.port, &k); let q = json!({"kind":"trust","host":self.host.name,"address":format!("{}, port {}", self.host.addr, self.host.port),"type":k.algorithm().to_string(),"print":k.fingerprint(HashAlg::Sha256).to_string()});
        let (ask, replace) = match v { Verdict::Known => return Ok(true), Verdict::Revoked { .. } => { *lock(&self.why) = Some("This server's key is marked as revoked in known_hosts".into()); return Ok(false) }
            Verdict::Unknown | Verdict::OtherType { .. } => (q, false),
            Verdict::Changed { line } => { let mut q = q; q["kind"] = json!("changed"); q["line"] = json!(line); q["old"] = json!(hostkeys::saved(&text, line).map(|k| k.fingerprint(HashAlg::Sha256).to_string())); (q, true) } };
        self.asking.store(true, std::sync::atomic::Ordering::Relaxed); let answer = core.ask(ask).await; self.asking.store(false, std::sync::atomic::Ordering::Relaxed);
        if answer.is_none() { *lock(&self.why) = Some(if replace { "Not connected: the server's identity changed" } else { "Cancelled" }.into()); return Ok(false) }
        save_known(&core, &self.host, &k, replace).context("Could not save to known_hosts")?; Ok(true)
    }
    // Agent forwarding: only for a server it is switched on for.
    async fn server_channel_open_agent_forward(&mut self, ch: Channel<client::Msg>, reply: client::ChannelOpenHandle, _: &mut client::Session) -> Result<()> {
        if self.host.forward && let Ok(mut agent) = agent_line().await {
            reply.accept().await; tokio::spawn(async move { let _ = tokio::io::copy_bidirectional(&mut ch.into_stream(), &mut agent).await; }); return Ok(())
        }
        reply.reject(ChannelOpenFailure::AdministrativelyProhibited).await; Ok(())
    }
    // Remote tunnels: only ports this app asked for are accepted.
    async fn server_channel_open_forwarded_tcpip(&mut self, ch: Channel<client::Msg>, _: &str, port: u32, _: &str, _: u32, reply: client::ChannelOpenHandle, _: &mut client::Session) -> Result<()> {
        let Some((h, p)) = lock(&self.forwards).get(&port).cloned() else { return Ok(()) }; reply.accept().await;
        tokio::spawn(async move { if let Ok(mut s) = TcpStream::connect((h.as_str(), p)).await { let _ = tokio::io::copy_bidirectional(&mut ch.into_stream(), &mut s).await; } }); Ok(())
    }
}

fn plain(e: anyhow::Error, h: &Host) -> anyhow::Error { let t = format!("{e:#}"); let l = t.to_lowercase();
    if l.contains("refused") && l.contains("connection") { anyhow!("{} refused the connection on port {}", h.addr, h.port) } else if l.contains("lookup") || l.contains("nodename") || l.contains("no such host") || l.contains("name or service") || l.contains("no address") { anyhow!("Cannot find a server called {}", h.addr) } else if l.contains("no route") || l.contains("unreachable") { anyhow!("Cannot reach {}. Check your network or VPN", h.addr) } else if l.contains("no common") { anyhow!("{} only offers old encryption this app does not use. {t}", h.name) } else { e } }

pub(crate) fn same(a: &Host, b: &Host) -> bool { a.addr == b.addr && a.port == b.port && a.user == b.user && a.key == b.key && a.jump == b.jump && a.proxy == b.proxy && a.login == b.login && a.pasted == b.pasted && a.forward == b.forward && a.files == b.files && a.root == b.root && (a.password.is_empty() || a.password == b.password) }
/// The shared connection to a server. Opens it when there is none.
pub async fn get(core: &Arc<Core>, host: &Host) -> Result<Arc<Conn>> {
    let slot = core.conns.lock().await.entry(host.id.clone()).or_default().clone(); let mut slot = slot.lock().await;
    // The open one is used only while it still matches the settings: an edited server gets a new connection.
    if let Some(c) = &*slot && !c.h.is_closed() && same(&c.host, host) && route(core, c) { return Ok(c.clone()) }
    let c = Box::pin(connect(core, host, 0)).await?; *slot = Some(c.clone()); watch(core.clone(), Arc::downgrade(&c)); Ok(c)
}
/// Whether the jump hosts a connection goes through are still set up as they were.
fn route(core: &Core, c: &Conn) -> bool { match &c._via { Some(v) => jump(core, c.host.jump.trim()).is_ok_and(|j| same(&v.host, &j)) && route(core, v), None => true } }
/// A place for one terminal on a connection, held from before the terminal is asked for until it is in the list.
pub struct Seat(Arc<Conn>);
impl Drop for Seat { fn drop(&mut self) { self.0.coming.fetch_sub(1, Ordering::SeqCst); } }
/// sshd allows 10 sessions on a connection. Seven terminals, then the next one, so files and figures still fit.
/// Terminals still on their way count too, or many opened at once would all take the same place.
fn taken<'a>(core: &'a Core, c: &Arc<Conn>) -> (std::sync::MutexGuard<'a, std::collections::HashMap<u32, crate::term::Pane>>, usize) { let p = lock(&core.panes); let n = p.values().filter(|p| p.conn.as_ref().is_some_and(|k| Arc::ptr_eq(k, c))).count() + c.coming.load(Ordering::SeqCst); (p, n) }
pub fn seat(core: &Core, c: &Arc<Conn>) -> Option<Seat> { let (_panes, n) = taken(core, c); (n < 7).then(|| { c.coming.fetch_add(1, Ordering::SeqCst); Seat(c.clone()) }) }
/// Held while a command runs, so closing the last terminal does not cut it off.
pub fn hold(c: &Arc<Conn>) -> Seat { c.coming.fetch_add(1, Ordering::SeqCst); Seat(c.clone()) }
/// Closes the connection when no terminal, file session or tunnel uses it, then the jump hosts nobody goes through anymore.
pub async fn release(core: &Core, id: &str) {
    let mut used: std::collections::HashSet<String> = { let p = lock(&core.panes); p.values().map(|p| p.host.clone()).collect() }; used.extend(core.tunnels.lock().await.values().map(|t| t.host.clone())); used.extend(lock(&core.kube).values().map(|c| c.host.id.clone()));
    if !used.contains(id) { let slot = core.conns.lock().await.get(id).cloned(); if let Some(s) = slot && let Ok(mut s) = s.try_lock() && s.as_ref().is_some_and(|c| !carries(core, c) && c.coming.load(Ordering::SeqCst) == 0 && c.below.load(Ordering::SeqCst) == 0) && let Some(c) = s.take() { let _ = c.h.disconnect(Disconnect::ByApplication, "", "").await; } }
    for _ in 0..6 { let all: Vec<_> = core.conns.lock().await.iter().filter(|(i, _)| !used.contains(*i)).map(|(_, s)| s.clone()).collect(); let mut idle = 0;
        for s in all { if let Ok(mut s) = s.try_lock() && let Some(c) = &*s { idle += 1; if !carries(core, c) && Arc::strong_count(c) == 1 && c.coming.load(Ordering::SeqCst) == 0 && c.below.load(Ordering::SeqCst) == 0 && let Some(c) = s.take() { let _ = c.h.disconnect(Disconnect::ByApplication, "", "").await; idle -= 1 } } }
        if idle == 0 { return } tokio::time::sleep(Duration::from_millis(150)).await }
}
/// Does another open connection go through this one?
fn carries(core: &Core, c: &Arc<Conn>) -> bool { fn through(mut x: Option<&Arc<Conn>>, c: &Arc<Conn>) -> bool { while let Some(k) = x { if Arc::ptr_eq(k, c) { return true } x = k._via.as_ref() } false }
    if lock(&core.panes).values().any(|p| p.conn.as_ref().is_some_and(|k| through(k._via.as_ref(), c)) || through(p._via.as_ref(), c)) { return true }
    core.conns.try_lock().is_ok_and(|m| m.values().any(|s| s.try_lock().is_ok_and(|s| s.as_ref().is_some_and(|k| through(k._via.as_ref(), c))))) }
/// A second connection, for servers that allow only 10 sessions on one. New terminals use it from now on.
pub async fn another(core: &Arc<Core>, host: &Host, full: &Arc<Conn>) -> Result<Arc<Conn>> {
    let slot = core.conns.lock().await.entry(host.id.clone()).or_default().clone(); let mut slot = slot.lock().await;
    // Another terminal asking at the same moment may have made it already.
    if let Some(c) = &*slot && !c.h.is_closed() && !Arc::ptr_eq(c, full) && same(&c.host, host) && taken(core, c).1 < 7 { return Ok(c.clone()) }
    let c = Box::pin(connect(core, host, 0)).await?; *slot = Some(c.clone()); watch(core.clone(), Arc::downgrade(&c)); Ok(c)
}
/// Opens the line to a server, through a proxy when one is set: socks5://name:port or http://name:port.
pub(crate) async fn dial(host: &Host) -> Result<TcpStream> {
    use tokio::io::{AsyncReadExt, AsyncWriteExt};
    if host.proxy.is_empty() { return Ok(TcpStream::connect((host.addr.as_str(), host.port)).await?) }
    let (kind, at) = host.proxy.split_once("://").unwrap_or(("socks5", &host.proxy)); let at = at.trim_end_matches('/'); let mut t = TcpStream::connect(at).await.map_err(|_| anyhow!("Cannot reach the proxy {at}"))?;
    match kind {
        "socks5" | "socks" => { t.write_all(&[5, 1, 0]).await?; let mut b = [0; 2]; t.read_exact(&mut b).await?; if b != [5, 0] { bail!("The proxy {at} wants a login, which this app does not support") }
            let mut q = vec![5, 1, 0, 3, host.addr.len() as u8]; q.extend(host.addr.bytes()); q.extend(host.port.to_be_bytes()); t.write_all(&q).await?; let mut r = [0; 4]; t.read_exact(&mut r).await?; if r[1] != 0 { bail!("The proxy {at} could not reach {}", host.addr) }
            let n = match r[3] { 1 => 4, 4 => 16, _ => t.read_u8().await? as usize } + 2; let mut skip = vec![0; n]; t.read_exact(&mut skip).await?; }
        "http" => { t.write_all(format!("CONNECT {0}:{1} HTTP/1.1\r\nHost: {0}:{1}\r\n\r\n", host.addr, host.port).as_bytes()).await?; let mut h = vec![]; while !h.ends_with(b"\r\n\r\n") { if h.len() > 8192 { bail!("The proxy {at} gave a strange answer") } h.push(t.read_u8().await?) }
            let first = String::from_utf8_lossy(&h).lines().next().unwrap_or("").to_string(); if first.split(' ').nth(1) != Some("200") { bail!("The proxy {at} refused: {first}") } }
        _ => bail!("Write the proxy as socks5://name:port or http://name:port") }
    Ok(t)
}
/// A server written as text: user@address:port. The user and the port can be left out.
pub fn typed_row(id: &str, t: &str) -> Row {
    let (user, rest) = t.rsplit_once('@').map_or((String::new(), t), |(u, r)| (u.into(), r)); // [fd00::1]:2222 carries a port; a bare IPv6 address has several colons and none.
    let (addr, port) = if let Some(r) = rest.strip_prefix('[') { r.split_once(']').map_or((r, 22u16), |(a, p)| (a, p.strip_prefix(':').and_then(|p| p.parse().ok()).unwrap_or(22))) } else if rest.matches(':').count() > 1 { (rest, 22u16) } else { rest.rsplit_once(':').and_then(|(a, p)| Some((a, p.parse().ok()?))).unwrap_or((rest, 22u16)) };
    Row::from([("id".into(), id.into()), ("name".into(), t.into()), ("address".into(), addr.into()), ("port".into(), port.to_string()), ("user".into(), user)])
}
fn jump(core: &Core, t: &str) -> Result<Host> {
    let r = lock(&core.store).rows("Hosts").into_iter().find(|r| r.get("name").is_some_and(|n| n.eq_ignore_ascii_case(t))); if let Some(r) = r { return Ok(resolve(core, &r)) }
    Ok(Host::from(&typed_row(&format!("jump-{t}"), t)))
}
async fn connect(core: &Arc<Core>, host: &Host, depth: u8) -> Result<Arc<Conn>> {
    if depth > 5 { bail!("Too many jump hosts in a row. Check for a loop") }
    if host.telnet { bail!("{} is a telnet server, and this needs SSH", host.name) }
    // Two servers that jump through each other would wait on each other's lock for ever.
    let (mut seen, mut next) = (vec![host.id.clone()], host.jump.clone()); while !next.is_empty() && !next.contains(',') && seen.len() < 8 { let j = jump(core, &next)?; if seen.contains(&j.id) { bail!("These servers use each other as jump host. Change the jump host of {}", j.name) } seen.push(j.id); next = j.jump }
    let text = known_text(core)?; let mut pref = Preferred::DEFAULT.clone(); pref.key = hostkeys::prefer(&text, &host.addr, host.port, pref.key.to_vec()).into();
    let cfg = Arc::new(client::Config { nodelay: true, preferred: pref, keepalive_interval: Some(Duration::from_secs(20)), keepalive_max: 6, ..Default::default() });
    let (forwards, why): (Forwards, Arc<Mutex<Option<String>>>) = Default::default(); let hd = Handler { core: Arc::downgrade(core), host: host.clone(), forwards: forwards.clone(), why: why.clone(), asking: Default::default() }; let asking = hd.asking.clone();
    let mut held = None;
    let (r, via) = if host.jump.is_empty() {
        let tcp = tokio::time::timeout(Duration::from_secs(12), dial(host)).await.map_err(|_| anyhow!("{} did not answer in 12 seconds", host.addr))?.map_err(|e| plain(e, host))?; let _ = tcp.set_nodelay(true);
        (patient(&host.addr, asking, client::connect_stream(cfg, tcp, hd)).await?, None)
    } else {
        let v = through(core, host, depth).await?; held = Some(Below::new(&v)); let ch = tokio::time::timeout(Duration::from_secs(15), v.h.channel_open_direct_tcpip(host.addr.clone(), host.port as u32, "127.0.0.1", 0)).await.map_err(|_| anyhow!("{} did not answer through {}", host.addr, v.host.name))?.map_err(|e| anyhow!("{} could not reach {}: {e}", v.host.name, host.addr))?;
        (patient(&host.addr, asking, client::connect_stream(cfg, ch.into_stream(), hd)).await?, Some(v))
    };
    let mut h = r.map_err(|e| match lock(&why).take() { Some(w) => anyhow!(w), None => plain(e, host) })?;
    let pw = login(core, &mut h, host).await?; if let Some(p) = &pw { lock(&core.typed).insert(host.id.clone(), p.clone()); }
    let bash = tokio::time::timeout(Duration::from_secs(4), exec(&h, "echo \"SC:$SHELL\"")).await.ok().and_then(|r| r.ok()).is_some_and(|(o, _)| o.lines().any(|l| l.starts_with("SC:") && l.ends_with("/bash")));
    Ok(Arc::new(Conn { coming: Default::default(), below: Default::default(), _held: held, no_sftp: Default::default(), h: ManuallyDrop::new(h), host: host.clone(), sudo: Mutex::new(pw), sftp: Default::default(), forwards, bash, _via: via }))
}

/// Waits 20 seconds for the SSH greeting; time spent on the question about a new key does not count.
async fn patient<T>(addr: &str, asking: Arc<std::sync::atomic::AtomicBool>, f: impl Future<Output = T>) -> Result<T> {
    tokio::pin!(f); let mut waited = 0;
    loop { tokio::select! { r = &mut f => return Ok(r), _ = tokio::time::sleep(Duration::from_millis(500)) => { if !asking.load(std::sync::atomic::Ordering::Relaxed) { waited += 1 } if waited >= 40 { bail!("{addr} did not answer as an SSH server") } } } }
}
/// The connection to the jump host of a server.
pub(crate) async fn through(core: &Arc<Core>, host: &Host, depth: u8) -> Result<Arc<Conn>> {
    let mut via = None; for (i, j) in host.jump.split(',').map(str::trim).filter(|x| !x.is_empty()).enumerate() { let mut j = jump(core, j)?; if i > 0 || j.id == host.id { bail!("Use one jump host here. For a chain, set a jump host on the jump host itself") } j.after.clear(); via = Some(if j.id.starts_with("jump-") { Box::pin(connect(core, &j, depth + 1)).await? } else { let s = core.conns.lock().await.entry(j.id.clone()).or_default().clone(); let mut s = s.lock().await; match &*s { Some(c) if !c.h.is_closed() && same(&c.host, &j) => c.clone(), _ => { let c = Box::pin(connect(core, &j, depth + 1)).await?; *s = Some(c.clone()); watch(core.clone(), Arc::downgrade(&c)); c } } }) }
    via.context("The jump host is empty")
}
fn expand(core: &Core, p: &str) -> PathBuf { p.strip_prefix("~/").or_else(|| p.strip_prefix("~\\").filter(|_| cfg!(windows))).map(|r| core.home.join(r)).unwrap_or_else(|| os::path(p)) }
async fn key(core: &Core, host: &Host, name: &str, text: String, slot: String, asked: bool) -> Result<Option<PrivateKey>> {
    let mut pass: Option<String> = None; let mut tries = 0;
    loop {
        match decode_secret_key(&text, pass.as_deref()) {
            Ok(k) => return Ok(Some(k)),
            Err(e) if pass.is_none() && !matches!(e, keys::Error::KeyIsEncrypted) && !text.contains("ENCRYPTED") => return if asked { Err(anyhow!("Cannot use the key {name}: {e}")) } else { Ok(None) },
            Err(_) if !asked => return Ok(None), Err(_) => {}
        }
        if tries == 0 && let Some(x) = secrets::get(slot.clone()).await && decode_secret_key(&text, Some(&x)).is_ok() { pass = Some(x); continue }
        if tries == 3 { bail!("Wrong passphrase") } tries += 1;
        let Some(a) = core.ask(json!({"kind":"passphrase","host":host.name,"key":name.rsplit('/').next(),"again":tries > 1})).await else { bail!("Cancelled") };
        let v = s(&a, "text").to_string(); if a["save"] == true && decode_secret_key(&text, Some(&v)).is_ok() { let _ = secrets::set(slot.clone(), v.clone()).await; } pass = Some(v);
    }
}
fn has(m: &MethodSet, k: MethodKind) -> bool { m.iter().any(|x| *x == k) }
/// Key, then agent, then your usual keys, then code or password. Returns the password when one was used, because sudo often takes the same one.
async fn login(core: &Core, h: &mut client::Handle<Handler>, host: &Host) -> Result<Option<String>> {
    let u = host.user.clone(); let mut left = match h.authenticate_none(u.clone()).await? { AuthResult::Success => return Ok(None), AuthResult::Failure { remaining_methods, .. } => remaining_methods };
    if has(&left, MethodKind::PublicKey) {
        let hash = h.best_supported_rsa_hash().await?.flatten(); let mut files = vec![]; if host.pasted { files.push((PathBuf::new(), true)) } else if !host.key.is_empty() { files.push((expand(core, &host.key), true)) }
        // A server given a password logs in with it, without trying keys first.
        if host.key.is_empty() && !host.pasted && host.password.is_empty() {
            if let Ok(line) = agent_line().await { let mut a = AgentClient::connect(line); for i in a.request_identities().await.unwrap_or_default().into_iter().take(4) { let k = i.public_key().into_owned(); let hh = if matches!(k.algorithm(), Algorithm::Rsa { .. }) { hash } else { None }; if let Ok(r) = h.authenticate_publickey_with(u.clone(), k, hh, &mut a).await { match r { AuthResult::Success => return Ok(None), AuthResult::Failure { remaining_methods, partial_success } => { left = remaining_methods; if partial_success { break } } } } } }
            for n in ["id_ed25519", "id_ecdsa", "id_rsa"] { let p = core.home.join(".ssh").join(n); if p.exists() { files.push((p, false)) } }
        }
        for (p, asked) in files { if !has(&left, MethodKind::PublicKey) || h.is_closed() { break }
            let name = if host.pasted { "you pasted".to_string() } else { p.display().to_string() };
            let text = if host.pasted { match secrets::get(format!("login:{}:key", host.login)).await { Some(t) => t, None => bail!("The pasted key of this login is no longer saved. Open the login and paste it again") } } else { std::fs::read_to_string(&p).with_context(|| format!("Cannot read the key {name}"))? };
            let slot = if host.login.is_empty() { format!("key:{name}:passphrase") } else { format!("login:{}:phrase", host.login) };
            let Some(k) = key(core, host, &name, text, slot, asked).await? else { continue };
            // A certificate beside the key (name-cert.pub), as ssh does it.
            let cert = PathBuf::from(format!("{}-cert.pub", p.display())); if cert.exists() && let Ok(c) = load_openssh_certificate(&cert) { match h.authenticate_openssh_cert(u.clone(), PrivateKeyWithHashAlg::new(Arc::new(k.clone()), hash.filter(|_| matches!(k.algorithm(), Algorithm::Rsa { .. }))), c).await? { AuthResult::Success => return Ok(None), AuthResult::Failure { .. } => {} } }
            let hh = if matches!(k.algorithm(), Algorithm::Rsa { .. }) { hash } else { None };
            match h.authenticate_publickey(u.clone(), PrivateKeyWithHashAlg::new(Arc::new(k), hh)).await? { AuthResult::Success => return Ok(None), AuthResult::Failure { remaining_methods, .. } => left = remaining_methods } }
    }
    let mut saved = if has(&left, MethodKind::Password) || has(&left, MethodKind::KeyboardInteractive) { let t = lock(&core.typed).remove(&host.id); t.or_else(|| Some(host.password.clone()).filter(|p| !p.is_empty())) } else { None };
    for n in 0..4 {
        let again = n > 0; let mut used: Option<String> = None; let mut keep = false;
        if has(&left, MethodKind::Password) {
            let p = match saved.take() { Some(p) => p, None => { let Some(a) = question(core, h, host, json!({"kind":"password","host":host.name,"id":host.id,"user":u,"again":again})).await? else { bail!("Cancelled") }; keep = a["save"] == true; s(&a, "text").into() } };
            match h.authenticate_password(u.clone(), p.clone()).await? { AuthResult::Success => { if keep { core.remember(&host.id, &p) } return Ok(Some(p)) } AuthResult::Failure { remaining_methods, .. } => left = remaining_methods }
        } else if has(&left, MethodKind::KeyboardInteractive) {
            let mut r = h.authenticate_keyboard_interactive_start(u.clone(), None).await?;
            loop { match r {
                Kbd::Success => { if keep && let Some(p) = &used { core.remember(&host.id, p) } return Ok(used) }
                Kbd::Failure { remaining_methods, .. } => { left = remaining_methods; break }
                Kbd::InfoRequest { name, instructions, prompts } => { let mut out = vec![];
                    for q in &prompts { let pw = !q.echo && q.prompt.to_lowercase().contains("password"); let v = match saved.take().filter(|_| pw) { Some(p) => p, None => { let Some(a) = question(core, h, host, json!({"kind":"code","host":host.name,"id":host.id,"user":u,"title":name,"text":instructions,"prompt":q.prompt,"echo":q.echo,"again":again,"canSave":pw})).await? else { bail!("Cancelled") }; keep |= pw && a["save"] == true; s(&a, "text").to_string() } }; if pw { used = Some(v.clone()) } out.push(v) }
                    r = h.authenticate_keyboard_interactive_respond(out).await? } } }
        } else { bail!("{} did not accept any of your keys for {u}. Choose the right key or user in the server settings", host.name) }
        if h.is_closed() { break }
    }
    bail!("{} refused the login for {u}", host.name)
}

/// A login question, dropped with a message when the server stops waiting for the answer.
async fn question(core: &Core, h: &client::Handle<Handler>, host: &Host, v: serde_json::Value) -> Result<Option<serde_json::Value>> {
    core.ask_while(v, || h.is_closed()).await.map_err(|_| anyhow!("{} closed the connection while waiting for the answer. Connect again", host.name))
}

/// Runs one command and returns its output and exit code.
pub async fn exec(h: &client::Handle<Handler>, cmd: &str) -> Result<(String, u32)> {
    let ch = h.channel_open_session().await?; ch.exec(true, cmd).await?; output(h, ch).await
}
/// Everything a command prints, and how it ended. A killed command is 255; a lost connection is an error.
async fn output(h: &client::Handle<Handler>, mut ch: Channel<client::Msg>) -> Result<(String, u32)> {
    let (mut o, mut code) = (vec![], None);
    while let Some(m) = ch.wait().await { match m { ChannelMsg::Data { data } | ChannelMsg::ExtendedData { data, .. } => { if o.len() < 256 << 10 { o.extend_from_slice(&data) } } ChannelMsg::ExitStatus { exit_status } => code = Some(exit_status), ChannelMsg::ExitSignal { .. } => code = Some(255), ChannelMsg::Failure => bail!("The server does not run commands"), _ => {} } }
    let code = match code { Some(c) => c, None if h.is_closed() => bail!("The connection was lost before the command finished"), None => 0 };
    Ok((String::from_utf8_lossy(&o).into_owned(), code))
}
/// The system a connected server runs, as the ID in /etc/os-release, or what uname says.
pub async fn os(core: &Arc<Core>, host: &str) -> Result<serde_json::Value> {
    let slot = core.conns.lock().await.get(host).cloned();
    let conn = match slot { Some(s) => s.lock().await.clone(), None => None };
    let Some(c) = conn else { return Ok(serde_json::Value::Null) };
    let out = tokio::time::timeout(Duration::from_secs(8), exec(&c.h, "cat /etc/os-release 2>/dev/null || uname -s")).await??.0;
    Ok(os_name(&out).into())
}
fn os_name(out: &str) -> String {
    let id = out.lines().find_map(|l| l.strip_prefix("ID=")).or_else(|| out.lines().next().filter(|l| !l.contains(['=', ' ']))).unwrap_or_default();
    id.trim_matches(['"', '\'']).to_ascii_lowercase().chars().filter(|c| c.is_ascii_alphanumeric() || *c == '-').take(24).collect()
}
#[test]
fn the_system_is_read_from_either_answer() {
    assert_eq!((os_name("NAME=\"Rocky Linux\"\nID=\"rocky\"\n"), os_name("PRETTY_NAME=x\nID=ubuntu\n"), os_name("Darwin\n"), os_name("Permission denied here\n")), ("rocky".into(), "ubuntu".into(), "darwin".into(), String::new()));
}
pub fn quote(t: &str) -> String { format!("'{}'", t.replace('\'', r"'\''")) }

impl Conn {
    /// The password for sudo: this session's, then Keychain, then ask.
    pub async fn sudo_password(&self, core: &Core, again: bool, stale: impl Fn() -> bool) -> Option<String> {
        let slot = format!("{}:sudo", self.host.id);
        if again { *lock(&self.sudo) = None; secrets::delete(slot.clone()).await }
        if let Some(p) = lock(&self.sudo).clone() { return Some(p) } if !again && let Some(p) = secrets::get(slot.clone()).await { *lock(&self.sudo) = Some(p.clone()); return Some(p) }
        if !again && !self.host.password.is_empty() { *lock(&self.sudo) = Some(self.host.password.clone()); return Some(self.host.password.clone()) }
        let a = core.ask_while(json!({"kind":"sudo","host":self.host.name,"user":self.host.user,"again":again}), || self.h.is_closed() || stale()).await.ok().flatten()?; if stale() { return None } let p = s(&a, "text").to_string(); if a["save"] == true { let _ = secrets::set(slot, p.clone()).await; } *lock(&self.sudo) = Some(p.clone()); Some(p)
    }
    /// Starts a command as root through "sudo su". Returns the channel once the command runs. One retry after a wrong password.
    pub async fn as_root(&self, core: &Core, cmd: &str) -> Result<Channel<client::Msg>> {
        // Logged in as root already, and such servers often have no sudo at all.
        if self.host.user == "root" { let ch = self.h.channel_open_session().await?; ch.exec(true, cmd).await?; return Ok(ch) }
        for again in [false, true] { let n = nonce(); let mut ch = self.h.channel_open_session().await?;
            ch.exec(true, format!("exec sudo -S -p ask{n} su -c {}", quote(&format!("echo ready{n} >&2; read -r go; {cmd}")))).await?; let (mut e, mut sent) = (String::new(), false);
            loop { match tokio::time::timeout(Duration::from_secs(20), ch.wait()).await.map_err(|_| anyhow!("sudo did not answer"))? {
                Some(ChannelMsg::ExtendedData { data, .. }) => { e += &String::from_utf8_lossy(&data); // The command starts only on this line: what it printed before we saw "ready" would be lost.
                    if e.contains(&format!("ready{n}")) { ch.data_bytes(b"\n".to_vec()).await?; return Ok(ch) }
                    match e.matches(&format!("ask{n}")).count() { 1 if !sent => { sent = true; let Some(p) = self.sudo_password(core, again, || false).await else { bail!("Cancelled") }; ch.data_bytes(format!("{p}\n").into_bytes()).await? } 2.. => { let _ = ch.close().await; break } _ => {} } }
                Some(ChannelMsg::Data { .. }) | Some(ChannelMsg::Success) | Some(ChannelMsg::WindowAdjusted { .. }) | Some(ChannelMsg::Eof) => {}
                Some(ChannelMsg::ExitStatus { .. }) | None => { let t = e.replace(&format!("ask{n}"), ""); bail!("{}", if t.trim().is_empty() { "This server did not allow sudo su" } else { t.trim() }) } _ => {} } } }
        bail!("sudo refused the password")
    }
}

/// Figures for the bottom bar, every 3 seconds, plus the response time.
const FIGURES: &str = r#"[ -r /proc/stat ] || exit 0; while :; do echo "S $(head -1 /proc/stat)"; echo "M $(awk '/^MemTotal|^MemAvailable/{printf "%s ",$2}' /proc/meminfo)"; echo "D $(df -P / | awk 'END{print $5}')"; echo "U $(cut -d. -f1 /proc/uptime)"; echo "N $(awk 'NR>2&&!/ lo:/{sub(/.*:/,"");r+=$1;t+=$9}END{print r,t}' /proc/net/dev)"; echo E || exit; sleep 3; done"#;
fn watch(core: Arc<Core>, c: Weak<Conn>) {
    tokio::spawn(async move {
        let Some(k) = c.upgrade() else { return }; let id = k.host.id.clone(); let ch = k.h.channel_open_session().await; let mut buf = String::new();
        let mut ch = match ch { Ok(ch) => { let _ = ch.exec(true, FIGURES).await; Some(ch) } Err(_) => None }; drop(k); let mut last = Instant::now() - Duration::from_secs(9);
        loop {
            if last.elapsed() > Duration::from_secs(3) { last = Instant::now(); let Some(k) = c.upgrade() else { return }; if k.h.is_closed() { core.event(json!({"ev":"down","host":id})); drop(k); crate::term::lost(&core, &id); crate::tunnels::lost(&core, &id).await; return } if Arc::strong_count(&k) == 1 { return } let t = Instant::now(); if tokio::time::timeout(Duration::from_secs(10), k.h.send_ping()).await.is_ok_and(|r| r.is_ok()) { core.event(json!({"ev":"ping","host":id,"ms":t.elapsed().as_millis() as u64})) } }
            match &mut ch { Some(x) => match tokio::time::timeout(Duration::from_secs(4), x.wait()).await { Ok(Some(ChannelMsg::Data { data })) => { buf += &String::from_utf8_lossy(&data); while let Some(i) = buf.find("E\n") { core.event(json!({"ev":"figures","host":id,"text":buf[..i]})); buf.drain(..i + 2); } if buf.len() > 8192 { buf.clear() } } Ok(None) => ch = None, _ => {} }, None => tokio::time::sleep(Duration::from_secs(3)).await }
        }
    });
}

/// One command on several servers. Every result arrives as its own event.
pub async fn many(core: &Arc<Core>, a: &V) -> Result<V> {
    let (cmd, root, run) = (s(a, "cmd").to_string(), a["root"] == true, a["run"].clone());
    for id in a["hosts"].as_array().context("no servers")?.iter().filter_map(|x| x.as_str().map(String::from)) { let (core, cmd, run) = (core.clone(), cmd.clone(), run.clone());
        tokio::spawn(async move { let up = async { let h = core.host(&id)?; get(&core, &h).await }.await; let work = async { let c = up?; let _held = hold(&c);
                if !root { return match exec(&c.h, &cmd).await { Err(e) if e.to_string().contains("open channel") => { let other = another(&core, &c.host.clone(), &c).await?; let _held = hold(&other); exec(&other.h, &cmd).await } r => r } } let ch = c.as_root(&core, &cmd).await?; output(&c.h, ch).await };
            let r: Result<(String, u32)> = tokio::time::timeout(Duration::from_secs(180), work).await.unwrap_or_else(|_| Err(anyhow!("No answer in 3 minutes")));
            core.event(match r { Ok((o, c)) => json!({"ev":"many","run":run,"host":id,"out":o.trim_end(),"code":c}), Err(e) => json!({"ev":"many","run":run,"host":id,"out":e.to_string(),"code":-1}) }); release(&core, &id).await }); }
    Ok(V::Null)
}

/// Reads ~/.ssh/config. The real ssh program resolves each name, so Include, Match and wildcards work.
pub fn import(core: &Core) -> Result<V> {
    fn names(p: &std::path::Path, home: &std::path::Path, out: &mut Vec<String>, depth: u8) { let Ok(t) = std::fs::read_to_string(p) else { return };
        for l in t.lines() { let l = l.trim().replace('=', " "); let mut w = l.split_whitespace(); match w.next().map(|x| x.to_lowercase()).as_deref() { Some("host") => out.extend(w.take_while(|x| !x.starts_with('#')).map(|x| x.trim_matches('"').to_string()).filter(|x| !x.contains(['*', '?', '!']))),
            Some("include") if depth < 4 => for i in w.take_while(|x| !x.starts_with('#')) { let i = i.trim_matches('"'); let full = i.strip_prefix("~/").map(|r| home.join(r)).unwrap_or_else(|| if i.starts_with('/') || std::path::Path::new(i).is_absolute() { i.into() } else { home.join(".ssh").join(i) }); match (full.file_name().and_then(|f| f.to_str()).filter(|f| f.contains('*')), full.parent()) { (Some(pat), Some(d)) => { let (a, b) = pat.split_once('*').unwrap(); let mut v: Vec<_> = std::fs::read_dir(d).into_iter().flatten().flatten().map(|e| e.path()).filter(|e| e.file_name().and_then(|f| f.to_str()).is_some_and(|f| f.starts_with(a) && f.ends_with(b))).collect(); v.sort(); for f in v { names(&f, home, out, depth + 1) } } _ => names(&full, home, out, depth + 1) } }, _ => {} } } }
    let cfg = core.home.join(".ssh/config"); let mut all = vec![]; names(&cfg, &core.home, &mut all, 0); let mut seen = std::collections::HashSet::new(); all.retain(|n| seen.insert(n.clone())); let mut rows = vec![];
    // What ssh says with no config at all: those keys and that user are its own defaults, not something chosen.
    let plain = std::process::Command::new("ssh").args(["-F", if cfg!(windows) { "NUL" } else { "/dev/null" }, "-G", "--", "x"]).quiet().output()?; let plain = String::from_utf8_lossy(&plain.stdout).into_owned();
    let usual: Vec<&str> = plain.lines().filter_map(|l| l.strip_prefix("identityfile ")).collect(); let me = plain.lines().find_map(|l| l.strip_prefix("user ")).unwrap_or("");
    for n in all.iter().take(500) { let o = std::process::Command::new("ssh").arg("-F").arg(&cfg).args(["-G", "--", n]).quiet().output()?; let o = String::from_utf8_lossy(&o.stdout).into_owned(); let g = |k: &str| o.lines().find_map(|l| l.strip_prefix(k)?.strip_prefix(' ')).unwrap_or("").to_string(); let host = g("hostname"); if host.is_empty() { continue }
        let user = g("user"); let user = if user == me { String::new() } else { user };
        let file = o.lines().filter_map(|l| l.strip_prefix("identityfile ")).find(|p| !usual.contains(p)).unwrap_or("").replace("%h", &host).replace("%r", &g("user")).replace("%n", n).replace("%p", &g("port")).replace("%d", &core.home.to_string_lossy()); let through = { let c = g("proxycommand"); let w: Vec<&str> = c.split_whitespace().collect(); if w.first().is_some_and(|p| p.ends_with("ssh") || p.ends_with("ssh.exe")) && w.contains(&"-W") { w.last().filter(|h| !h.starts_with('-') && !h.contains('%') && w.len() > 3 && w[w.len() - 2] != "-W").map(|h| h.to_string()) } else { None } };
        let jump = g("proxyjump");
        let jump = match through { Some(h) if jump.is_empty() || jump == "none" => h, _ => jump };
        rows.push(json!({"name":n,"address":host,"port":g("port"),"user":user,"key":file,"jump":if jump == "none" { String::new() } else { jump }})) }
    // "ProxyJump a,b": the server goes through b, and b goes through a.
    for i in 0..rows.len() { let chain: Vec<String> = s(&rows[i], "jump").split(',').map(|x| x.trim().to_string()).collect(); if chain.len() < 2 { continue }
        if !chain[1..].iter().all(|h| rows.iter().any(|r| s(r, "name") == h)) { continue }
        for w in chain.windows(2) { if let Some(r) = rows.iter_mut().find(|r| s(r, "name") == w[1]) && s(r, "jump").is_empty() { r["jump"] = json!(w[0]) } }
        rows[i]["jump"] = json!(chain.last()) }
    Ok(json!(rows))
}
#[cfg(test)]
#[path = "unit/ssh.rs"]
mod unit;
