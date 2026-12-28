//! Terminals: on a server or on this Mac, with the same flow control for both.
use crate::{Core, files, lock, logs::Log, nonce, ssh::{self, Conn, quote}, telnet::{self, Telnet}};
use anyhow::{Result, anyhow, bail};
use portable_pty::{CommandBuilder, PtySize, native_pty_system};
use russh::ChannelMsg;
use serde_json::{Value as V, json};
use std::{collections::VecDeque, io::{Read, Write}, sync::{Arc, Mutex, atomic::{AtomicBool, AtomicU8, Ordering::Relaxed}}, time::Duration};
use tokio::sync::{Semaphore, mpsc};

const WINDOW: usize = 1 << 20; // bytes the window may still have to draw before we pause the server
/// Startup commands still to run, one per prompt.
type Todo = Arc<Mutex<VecDeque<Step>>>; #[derive(Clone, PartialEq)] enum Step { Line(String), Root, IfRoot }
fn lines(t: &str) -> impl Iterator<Item = Step> { t.lines().map(str::trim).filter(|l| !l.is_empty()).map(|l| Step::Line(l.into())) }
enum Cmd { Input(Vec<u8>), Size(u16, u16), Close }
pub struct Pane { pub host: String, tx: mpsc::UnboundedSender<Cmd>, credit: Arc<Semaphore>, pub conn: Option<Arc<Conn>>, files: bool, gone: Arc<tokio::sync::Notify>, todo: Todo, pid: Option<u32>, armed: Arc<AtomicU8>, echo: Arc<AtomicBool>, bash: bool, pub _via: Option<Arc<Conn>> }
impl Pane {
    pub fn input(&self, b: Vec<u8>) { let _ = self.tx.send(Cmd::Input(b)); }
    pub fn size(&self, c: u16, r: u16) { if c > 1 && r > 1 { let _ = self.tx.send(Cmd::Size(c, r)); } }
    pub fn ack(&self, n: usize) { self.credit.add_permits(n.min(WINDOW)) }
    pub fn cwd(&self) -> Option<String> { cwd(self.pid?) }
}
#[cfg(target_os = "macos")]
fn cwd(pid: u32) -> Option<String> { unsafe {
    let mut i: libc::proc_vnodepathinfo = std::mem::zeroed(); let n = std::mem::size_of_val(&i) as i32;
    if libc::proc_pidinfo(pid as i32, libc::PROC_PIDVNODEPATHINFO, 0, &mut i as *mut _ as *mut _, n) != n { return None }
    Some(std::ffi::CStr::from_ptr(i.pvi_cdir.vip_path.as_ptr() as *const _).to_string_lossy().into_owned()) } }
#[cfg(not(target_os = "macos"))]
fn cwd(pid: u32) -> Option<String> { Some(std::fs::read_link(format!("/proc/{pid}/cwd")).ok()?.to_string_lossy().into_owned()) }

async fn flush(core: &Core, id: u32, credit: &Semaphore, log: &mut Option<Log>, b: &mut Vec<u8>) { if b.is_empty() { return } if let Some(l) = log { l.add(b) } if let Ok(p) = credit.acquire_many(b.len().min(WINDOW) as u32).await { p.forget() } core.send(id, b); b.clear() }
fn ended(core: &Core, id: u32, code: Option<u32>, lost: bool) { core.leave(id); core.event(json!({"ev":"ended","id":id,"code":code,"lost":lost})) }

/// What bash runs at login: report the folder and user before every prompt, and know how to become root.
/// A typed `sudo su` goes the same way, so the root shell reports too. Its password is typed by hand: we only
/// fill one in after we were asked for root.
fn hello(ask: &str, env: &str, forward: bool) -> String {
    let hook = r#"printf "\033]7;file://%s@h%s\007" "$EUID" "$PWD""#;
    // Variables of the server and the forwarded agent go into the root shell too: sudo would drop them.
    let env = format!("export SC_ENV={}; eval \"$SC_ENV\"; ", quote(env)); let agent = if forward { "${SSH_AUTH_SOCK:+export SSH_AUTH_SOCK=$(printf %q \"$SSH_AUTH_SOCK\");} " } else { "" };
    format!("{env}export PROMPT_COMMAND={}; export SC_ASK={}; become_root() {{ [ $EUID = 0 ] && return; sudo -p \"$SC_ASK\" su --session-command \"$SC_ENV {agent}export PROMPT_COMMAND=$(printf %q \"$PROMPT_COMMAND\"); exec bash\"; }}; export -f become_root; sudo() {{ if [ -t 0 ] && [ -t 1 ] && {{ [ \"$*\" = su ] || [ \"$*\" = \"su -\" ]; }}; then command sudo \"$@\" --session-command \"$SC_ENV {agent}export PROMPT_COMMAND=$(printf %q \"$PROMPT_COMMAND\"); exec bash\"; else command sudo \"$@\"; fi; }}; export -f sudo; export HISTIGNORE=\"${{HISTIGNORE:+$HISTIGNORE:}} become_root\"; [ -e ~/.hushlogin ] || cat /run/motd.dynamic /etc/motd 2>/dev/null; exec -l bash", quote(hook), quote(ask))
}

/// "NAME=value" lines as export commands. Lines that are not a variable are left out.
fn exports(env: &str) -> String {
    env.lines().filter_map(|l| { let l = l.trim(); let (k, v) = l.strip_prefix("export ").unwrap_or(l).split_once('=')?; let k = k.trim();
        if k.is_empty() || k.starts_with(|c: char| c.is_ascii_digit()) || !k.chars().all(|c| c.is_ascii_alphanumeric() || c == '_') { return None }
        let v = v.trim(); let v = ['"', '\''].iter().find_map(|q| v.strip_prefix(*q)?.strip_suffix(*q)).unwrap_or(v); let literal = l.ends_with('\'');
        // $NAME still means the variable; nothing that would run a command does.
        let set = if literal { quote(v) } else { format!("\"{}\"", v.replace('\\', "\\\\").replace('"', "\\\"").replace('`', "\\`").replace("$(", "\\$(")) };
        Some(format!("export {k}={set};")) }).collect::<Vec<_>>().join(" ")
}
/// A channel that is closed again when whoever asked for it has stopped waiting.
struct Shut(Option<russh::Channel<russh::client::Msg>>);
impl Drop for Shut { fn drop(&mut self) { if let Some(c) = self.0.take() { tokio::spawn(async move { let _ = c.close().await; }); } } }
async fn session(c: &Arc<Conn>) -> Result<Shut, russh::Error> {
    let (tx, rx) = tokio::sync::oneshot::channel(); let c = c.clone();
    tokio::spawn(async move { let _ = tx.send(c.h.channel_open_session().await.map(|ch| Shut(Some(ch)))); });
    rx.await.unwrap_or(Err(russh::Error::Disconnect))
}
/// A session for files only: no terminal, the same shared connection.
pub async fn files(core: &Arc<Core>, id: u32, host: &str) -> Result<V> {
    if id == 0 || lock(&core.panes).contains_key(&id) { bail!("That session is already open") }
    let conn = if host == "local" { None } else { Some(ssh::get(core, &core.host(host)?).await?) }; let (tx, _) = mpsc::unbounded_channel();
    let _hold = conn.as_ref().map(ssh::hold);
    let scp = match &conn { Some(c) => files::uses_shell(core, c).await?, None => false };
    lock(&core.panes).insert(id, Pane { host: host.into(), tx, credit: Arc::new(Semaphore::new(0)), conn, files: true, gone: Default::default(), todo: Default::default(), pid: None, armed: Default::default(), echo: Default::default(), bash: false, _via: None }); Ok(json!({"scp":scp}))
}
/// The connection is gone: tell the file sessions that used it. Terminals notice by themselves.
pub fn lost(core: &Core, host: &str) { let mut p = lock(&core.panes); let gone: Vec<u32> = p.iter().filter(|(_, p)| p.files && p.host == host && p.conn.as_ref().is_some_and(|c| c.h.is_closed())).map(|(i, _)| *i).collect(); for i in &gone { p.remove(i); } drop(p); for i in gone { ended(core, i, None, true) } }

pub async fn open(core: &Arc<Core>, id: u32, host: &str, cols: u16, rows: u16, run: &str, kube: &str) -> Result<V> {
    if id == 0 || lock(&core.panes).contains_key(&id) { bail!("That terminal is already open") }
    if host == "local" { return local(core, id, cols, rows, run, kube) }
    let h = core.host(host)?; if h.telnet { return plain(core, id, h, cols, rows).await }
    let conn = ssh::get(core, &h).await?;
    let (mut conn, mut refused) = (conn, 0);
    let (_seat, ch) = loop {
        if let Some(seat) = ssh::seat(core, &conn) { match session(&conn).await { Ok(ch) => break (seat, ch), Err(e) => { refused += 1; if refused > 2 { bail!("{} does not allow another terminal: {e}", h.name) } } } }
        conn = ssh::another(core, &h, &conn).await?;
    };
    let open = ch.0.as_ref().ok_or(anyhow!("Closed"))?;
    open.request_pty(true, "xterm-256color", cols as u32, rows as u32, 0, 0, &[]).await?;
    let ask = format!("\x1b]777;{}\x07Password for root: ", nonce()); // the number is invisible, only we know it
    if conn.host.forward { let _ = open.agent_forward(false).await; }
    let env = exports(&h.env); if conn.bash { open.exec(true, hello(&ask, &env, conn.host.forward)).await? } else if env.is_empty() { open.request_shell(true).await? } else { open.exec(true, format!("{env} exec \"$SHELL\" -l")).await? }
    let mut ch = ch; let (mut rd, wr) = ch.0.take().ok_or(anyhow!("Closed"))?.split(); let (tx, mut rx) = mpsc::unbounded_channel(); let credit = Arc::new(Semaphore::new(WINDOW)); let armed = Arc::new(AtomicU8::new(0)); let echo = Arc::new(AtomicBool::new(false));
    let start = core.setting("start"); let mut plan: VecDeque<Step> = lines(&start).collect(); if h.root { plan.push_back(Step::Root); plan.push_back(Step::IfRoot); plan.extend(lines(&start)) } plan.extend(lines(&h.after)); plan.extend(lines(run)); let todo: Todo = Arc::new(Mutex::new(if conn.bash { plan.clone() } else { Default::default() }));
    let gone: Arc<tokio::sync::Notify> = Default::default(); let shut = gone.clone();
    let pane = Pane { host: host.into(), tx: tx.clone(), credit: credit.clone(), conn: Some(conn.clone()), files: false, gone: gone.clone(), todo: todo.clone(), pid: None, armed: armed.clone(), echo: echo.clone(), bash: conn.bash, _via: None }; lock(&core.panes).insert(id, pane);
    let mut log = Log::start(core, &h.name);
    tokio::spawn(async move { while let Some(c) = rx.recv().await { if match c { Cmd::Input(b) => tokio::select! { r = wr.data_bytes(b) => r, _ = shut.notified() => { let _ = wr.signal(russh::Sig::HUP).await; let _ = wr.close().await; Err(russh::Error::Disconnect) } }, Cmd::Size(c, r) => wr.window_change(c as u32, r as u32, 0, 0).await, Cmd::Close => { let _ = wr.signal(russh::Sig::HUP).await; let _ = wr.close().await; break } }.is_err() { break } } });
    let every = lines(&start).count(); let (core2, bash) = (core.clone(), conn.bash); let c2 = conn.clone();
    tokio::spawn(async move { let (mut b, mut tail, mut code): (Vec<u8>, Vec<u8>, _) = (vec![], vec![], None); let ask = ask.into_bytes(); let mut seen: Vec<u8> = vec![]; let turn: Arc<std::sync::atomic::AtomicU32> = Default::default();
        loop {
            let m = if b.is_empty() { tokio::select! { m = rd.wait() => m, _ = gone.notified() => { turn.fetch_add(1, Relaxed); return } } } else { // a closed terminal must let go of the connection
                match tokio::time::timeout(Duration::from_millis(5), rd.wait()).await { Ok(m) => m, Err(_) => { flush(&core2, id, &credit, &mut log, &mut b).await; continue } } };
            match m {
                Some(ChannelMsg::Data { data }) | Some(ChannelMsg::ExtendedData { data, .. }) => { b.extend_from_slice(&data); if echo.load(Relaxed) && let Some(i) = b.windows(12).position(|w| w == b" become_root") { b.splice(i..i + 12, b"sudo su".iter().copied()); echo.store(false, Relaxed) } // show what was meant, not our helper's name
                    // Every prompt carries the user number. The next startup command goes out only then.
                    if lock(&todo).is_empty() { seen.clear() } else { seen.extend_from_slice(&data); while let Some(i) = seen.windows(11).position(|w| w == b"\x1b]7;file://") { let Some(j) = seen[i + 11..].iter().position(|c| *c == b'@') else { break }; let is_root = &seen[i + 11..i + 11 + j] == b"0"; seen.drain(..i + 12 + j);
                        let mut next = lock(&todo).pop_front();
                        // Already root: there is nothing to become, and the commands for every server have run.
                        if is_root && next == Some(Step::Root) { let mut t = lock(&todo); if t.front() == Some(&Step::IfRoot) { t.pop_front(); for _ in 0..every { t.pop_front(); } } next = t.pop_front(); }
                        if next == Some(Step::IfRoot) { if is_root { next = lock(&todo).pop_front() } else { lock(&todo).clear(); next = None } }
                        match next { Some(Step::Line(l)) => { let tx = tx.clone(); tokio::spawn(async move { tokio::time::sleep(Duration::from_millis(40)).await; let _ = tx.send(Cmd::Input(format!("{l}\r").into_bytes())); }); } Some(Step::Root) => { let c = core2.clone(); tokio::spawn(async move { tokio::time::sleep(Duration::from_millis(40)).await; let _ = become_root(&c, id, false); }); } _ => {} } } let cut = seen.len().saturating_sub(40); seen.drain(..cut); }
                    // The password goes only to our own prompt, only after we asked for root, three tries at most.
                    let n = armed.load(Relaxed); if n > 0 { tail.extend_from_slice(&data); let cut = tail.len().saturating_sub(400); tail.drain(..cut); if tail.ends_with(&ask) { tail.clear(); armed.store(if n > 3 { 0 } else { n + 1 }, Relaxed); let (c, k, tx, armed, turn) = (core2.clone(), c2.clone(), tx.clone(), armed.clone(), turn.clone()); let mine = turn.fetch_add(1, Relaxed) + 1; tokio::spawn(async move { let p = k.sudo_password(&c, n > 1, || turn.load(Relaxed) != mine).await; if turn.load(Relaxed) != mine { return } match p { Some(p) => { let _ = tx.send(Cmd::Input(format!("{p}\n").into_bytes())); } None => { armed.store(0, Relaxed); let _ = tx.send(Cmd::Input(vec![3])); } } }); } else if tail.windows(11).rposition(|w| w == b"\x1b]7;file://").is_some_and(|i| n > 1 || tail.get(i + 11) == Some(&b'0') || tail[..i].windows(11).any(|w| w == b"become_root")) { armed.store(0, Relaxed); turn.fetch_add(1, Relaxed); tail.clear() } /* any later prompt ends the wait */ }
                    if b.len() > 128 << 10 { flush(&core2, id, &credit, &mut log, &mut b).await } }
                Some(ChannelMsg::ExitStatus { exit_status }) => code = Some(exit_status),
                Some(ChannelMsg::ExitSignal { .. }) => code = Some(255), None => break, _ => {} } }
        flush(&core2, id, &credit, &mut log, &mut b).await; drop(log); let h = lock(&core2.panes).remove(&id).map(|p| p.host); ended(&core2, id, code, code.is_none()); drop(c2); if let Some(h) = h { ssh::release(&core2, &h).await } });
    // Without bash there are no prompts to wait for, so the commands go out at once.
    if !bash { for x in plan { match x { Step::Line(l) => core.fast("input", &json!({"id":id,"d":format!("{l}\r")})), Step::Root => { core.fast("input", &json!({"id":id,"d":"sudo su\r"})); break } Step::IfRoot => {} } } }
    Ok(json!({"follow":conn.bash,"user":h.user}))
}
/// Becomes root in an open terminal, then runs the commands set for every server.
pub async fn root(core: &Arc<Core>, id: u32) -> Result<V> { become_root(core, id, true)?; Ok(V::Null) }
/// Clears a half-typed line first.
fn become_root(core: &Core, id: u32, start: bool) -> Result<()> { let set = core.setting("start"); let p = lock(&core.panes); let p = p.get(&id).ok_or(anyhow!("That terminal is closed"))?; if start && p.bash { let mut t = lock(&p.todo); t.clear(); t.push_back(Step::IfRoot); t.extend(lines(&set)) } if p.bash { p.armed.store(1, Relaxed); p.echo.store(true, Relaxed); p.input(b"\x15 become_root\r".to_vec()) } else { p.input(b"\x15sudo su\r".to_vec()) } Ok(()) }
pub async fn close(core: &Core, id: u32) { core.leave(id); let p = lock(&core.panes).remove(&id); if let Some(p) = p { let _ = p.tx.send(Cmd::Close); p.gone.notify_waiters(); p.gone.notify_one(); p.credit.close(); let h = p.host.clone(); drop(p); ssh::release(core, &h).await } }

/// A telnet session: no encryption, no login by us, no startup commands.
async fn plain(core: &Arc<Core>, id: u32, h: ssh::Host, cols: u16, rows: u16) -> Result<V> {
    use tokio::io::{AsyncRead, AsyncReadExt, AsyncWrite, AsyncWriteExt};
    trait Line: AsyncRead + AsyncWrite + Unpin + Send {} impl<T: AsyncRead + AsyncWrite + Unpin + Send> Line for T {}
    let (line, via): (Box<dyn Line>, Option<Arc<Conn>>) = if h.jump.is_empty() {
        (Box::new(tokio::time::timeout(Duration::from_secs(12), ssh::dial(&h)).await.map_err(|_| anyhow!("{} did not answer in 12 seconds", h.addr))?.map_err(|e| anyhow!("Cannot reach {} on port {}: {e}", h.addr, h.port))?), None)
    } else { let v = ssh::through(core, &h, 0).await?; let ch = tokio::time::timeout(Duration::from_secs(12), v.h.channel_open_direct_tcpip(h.addr.clone(), h.port as u32, "127.0.0.1", 0)).await.map_err(|_| anyhow!("{} did not answer in 12 seconds", h.addr))?.map_err(|e| anyhow!("{} could not reach {}: {e}", v.host.name, h.addr))?; (Box::new(ch.into_stream()), Some(v)) };
    let (mut rd, mut wr) = tokio::io::split(line); let (tx, mut rx) = mpsc::unbounded_channel(); let credit = Arc::new(Semaphore::new(WINDOW)); let gone: Arc<tokio::sync::Notify> = Default::default();
    lock(&core.panes).insert(id, Pane { host: h.id.clone(), tx, credit: credit.clone(), conn: None, files: false, gone: gone.clone(), todo: Default::default(), pid: None, armed: Default::default(), echo: Default::default(), bash: false, _via: via });
    let core2 = core.clone(); let mut log = Log::start(core, &h.name);
    tokio::spawn(async move {
        let mut t = Telnet::new(cols, rows); let mut buf = vec![0; 32 << 10]; let mut note = b"\x1b[33mTelnet: this connection is not encrypted.\x1b[0m\r\n".to_vec(); let mut lost = false;
        flush(&core2, id, &credit, &mut log, &mut note).await;
        loop {
            tokio::select! {
                _ = gone.notified() => return,
                c = rx.recv() => match c { Some(Cmd::Input(b)) => { if wr.write_all(&telnet::write(&b)).await.is_err() { break } } Some(Cmd::Size(c, r)) => { let v = t.resize(c, r); if wr.write_all(&v).await.is_err() { break } } _ => { let _ = wr.shutdown().await; break } },
                n = rd.read(&mut buf) => match n { Ok(0) => break, Err(_) => { lost = true; break } Ok(n) => { let (mut text, reply) = t.read(&buf[..n]); if !reply.is_empty() && wr.write_all(&reply).await.is_err() { break } flush(&core2, id, &credit, &mut log, &mut text).await } }
            }
        }
        drop(log); let h = lock(&core2.panes).remove(&id).map(|p| p.host); ended(&core2, id, if lost { None } else { Some(0) }, lost); if let Some(h) = h { ssh::release(&core2, &h).await } });
    Ok(json!({"follow":false,"user":h.user}))
}
/// Removes key files a quit or a crash left behind.
pub fn forget_keys(data: &std::path::Path) { let _ = std::fs::remove_dir_all(data.join("kube-run")); }
struct KeyFile(std::path::PathBuf);
impl Drop for KeyFile { fn drop(&mut self) { let _ = std::fs::remove_file(&self.0); } }
impl KeyFile {
    fn new(data: &std::path::Path, text: &str) -> Result<KeyFile> {
        use std::os::unix::fs::{DirBuilderExt, OpenOptionsExt};
        let dir = data.join("kube-run"); std::fs::DirBuilder::new().recursive(true).mode(0o700).create(&dir)?;
        let file = dir.join(crate::nonce()); let mut f = std::fs::OpenOptions::new().write(true).create_new(true).mode(0o600).open(&file)?;
        let key = KeyFile(file); f.write_all(text.as_bytes())?; Ok(key)
    }
}
// macOS bash has a plain prompt. Color it once, after the profile files, unless the user set their own.
const MAC_PROMPT: &str = r#"[ "$PS1" = '\h:\W \u\$ ' ] && PS1='\[\e[1;32m\]\u@\h\[\e[0m\]:\[\e[1;34m\]\w\[\e[0m\]\$ '; unset PROMPT_COMMAND"#;
fn local(core: &Arc<Core>, id: u32, cols: u16, rows: u16, run: &str, kube: &str) -> Result<V> {
    let size = |c, r| PtySize { cols: c, rows: r, pixel_width: 0, pixel_height: 0 }; let pty = native_pty_system().openpty(size(cols, rows))?;
    let sh = std::env::var("SHELL").unwrap_or_else(|_| "/bin/zsh".into()); let mut c = CommandBuilder::new(&sh); c.arg("-l"); c.env("TERM", "xterm-256color"); c.env("COLORTERM", "truecolor"); c.env("TERM_PROGRAM", "Hatch"); c.env("BASH_SILENCE_DEPRECATION_WARNING", "1"); c.env("CLICOLOR", "1"); if sh.ends_with("bash") { c.env("PROMPT_COMMAND", MAC_PROMPT) } if std::env::var("LANG").is_err() { c.env("LANG", "en_US.UTF-8") } c.cwd(&core.home);
    // kubectl works here too: the one inside the app, after any of your own.
    if let Some(d) = crate::kube::inside() { c.env("PATH", format!("{}:{}", std::env::var("PATH").unwrap_or_else(|_| "/usr/bin:/bin".into()), d.display())) }
    // A pasted kubeconfig, for a pod shell or live logs: a private file that lasts as long as this terminal.
    let key = if kube.is_empty() { None } else { let k = KeyFile::new(&core.data, kube)?; c.env("KUBECONFIG", &k.0); c.env("HATCH_KUBECONFIG", &k.0); Some(k) };
    let mut kid = pty.slave.spawn_command(c)?; drop(pty.slave); let pid = kid.process_id(); let mut rd = pty.master.try_clone_reader()?; let mut wr = pty.master.take_writer()?; let master = Mutex::new(pty.master); let mut killer = kid.clone_killer();
    let (tx, mut rx) = mpsc::unbounded_channel(); let first = tx.clone(); let start = [core.setting("startMac"), run.into()].join("\n"); let credit = Arc::new(Semaphore::new(WINDOW)); lock(&core.panes).insert(id, Pane { host: "local".into(), tx, credit: credit.clone(), conn: None, files: false, gone: Default::default(), todo: Default::default(), pid, armed: Default::default(), echo: Default::default(), bash: false, _via: None });
    let mut log = Log::start(core, "This Mac");
    std::thread::spawn(move || { while let Some(c) = rx.blocking_recv() { match c { Cmd::Input(b) => { if wr.write_all(&b).and_then(|_| wr.flush()).is_err() { break } } Cmd::Size(c, r) => { let _ = lock(&master).resize(size(c, r)); } Cmd::Close => { let _ = killer.kill(); break } } } });
    let (core, rt) = (core.clone(), tokio::runtime::Handle::current());
    std::thread::spawn(move || { let mut b = vec![0; 64 << 10]; let mut todo = Some((first, start)); while let Ok(n) = rd.read(&mut b) { if n == 0 { break } if let Some((tx, t)) = todo.take() { for x in lines(&t) { if let Step::Line(l) = x { let _ = tx.send(Cmd::Input(format!("{l}\r").into_bytes())); } } } match rt.block_on(credit.acquire_many(n as u32)) { Ok(p) => p.forget(), Err(_) => break } if let Some(l) = &mut log { l.add(&b[..n]) } core.send(id, &b[..n]) } drop(key); drop(log); drop(rd); let code = kid.wait().ok().map(|s| s.exit_code()); lock(&core.panes).remove(&id); ended(&core, id, code, false); });
    Ok(json!({"follow":true,"user":std::env::var("USER").unwrap_or_default()}))
}
