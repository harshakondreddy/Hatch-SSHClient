//! Files on a server as you or as root, and files on this Mac.
use crate::{Core, lock, os, s, shellfs::{self, Shell}, ssh::Conn};
use anyhow::{Context, Result, anyhow, bail};
use russh_sftp::{client::SftpSession, protocol::OpenFlags};
use serde_json::{Value as V, json};
use std::{path::{Path, PathBuf}, sync::{Arc, atomic::Ordering::Relaxed}, time::Instant};
use std::io::SeekFrom;
use tokio::{fs, io::{AsyncReadExt, AsyncSeekExt, AsyncWriteExt}};

const EDIT_LIMIT: u64 = 2 << 20;
const PROTECTED: [&str; 11] = ["", "/", "/etc", "/usr", "/var", "/bin", "/boot", "/home", "/root", "/lib", "/opt"];

/// How files of a server are reached: SFTP, or plain commands when it has none or the server is set to SCP.
enum Side<'a> { Sftp(Arc<SftpSession>), Shell(Shell<'a>) }
async fn side<'a>(core: &'a Core, c: &'a Conn, root: bool) -> Result<Side<'a>> {
    let shell = || Ok(Side::Shell(Shell { core, conn: c, root }));
    if c.host.files == "scp" || c.no_sftp[root as usize].load(Relaxed) { return shell() }
    match sftp(core, c, root).await { Ok(x) => Ok(Side::Sftp(x)), Err(e) if c.host.files != "sftp" && e.to_string() == NONE => { c.no_sftp[root as usize].store(true, Relaxed); shell() } Err(e) => Err(e) }
}
/// Whether a new file session on this server moves files with commands instead of SFTP.
pub async fn uses_shell(core: &Core, c: &Conn) -> Result<bool> { Ok(matches!(side(core, c, false).await?, Side::Shell(_))) }
const NONE: &str = "This server has no file access";
// The window's number for the transfer that is running, so Cancel can find it.
tokio::task_local! { static JOB: u64; static AGAIN: bool; }
/// Is this transfer asked to carry on where an earlier one stopped?
fn again() -> bool { AGAIN.try_with(|a| *a).unwrap_or(false) }
/// What a cut transfer leaves to carry on from. `part` is the half written file, or None for a file of a folder that
/// already arrived. `stamp` is the size and time of the source: a source that changed starts again from nothing.
pub struct Half { pub part: Option<String>, stamp: (u64, u64) }
const TAIL: u64 = 64 << 10;
async fn bytes_at<R: tokio::io::AsyncRead + tokio::io::AsyncSeek + Unpin>(f: &mut R, at: u64, k: u64) -> Option<Vec<u8>> { f.seek(SeekFrom::Start(at)).await.ok()?; let mut b = vec![0; k as usize]; f.read_exact(&mut b).await.ok()?; Some(b) }
/// How much of the half written copy can be kept: all of it, if its end is the same as the source at that place.
async fn kept<A, B>(half: &mut A, have: u64, source: &mut B, len: u64) -> Option<u64> where A: tokio::io::AsyncRead + tokio::io::AsyncSeek + Unpin, B: tokio::io::AsyncRead + tokio::io::AsyncSeek + Unpin {
    if have == 0 || have > len { return None } let k = have.min(TAIL);
    (bytes_at(half, have - k, k).await? == bytes_at(source, have - k, k).await? && bytes_at(half, 0, k).await? == bytes_at(source, 0, k).await?).then_some(have)
}
/// An upload has several writes on the way at once, so one that failed can leave a hole this far behind the end.
const IN_FLIGHT: u64 = 1 << 20;
/// A file arrived: forget what was kept for it in this folder. A half kept for another folder stays.
fn arrived(core: &Core, host: &str, source: &str, into: &str) {
    let mut h = lock(&core.halves); h.retain(|k, v| !(under(k, host, source) && k.rsplit('\0').next().is_some_and(|to| to.starts_with(into)) && v.part.is_none() | k.starts_with("n\0")));
}
/// Forgets what was kept for these sources. Local halves go now, ones on a server when its files are opened next.
pub fn discard(core: &Core, host: &str, sources: &[&str]) {
    let gone: Vec<(String, Half)> = { let mut h = lock(&core.halves); let keys: Vec<String> = h.keys().filter(|k| sources.iter().any(|s| under(k, host, s))).cloned().collect(); keys.into_iter().filter_map(|k| h.remove(&k).map(|v| (k, v))).collect() };
    for (k, v) in gone { let Some(p) = v.part else { continue }; let mut w = k.split('\0'); match w.next() { Some("u") => { let (host, root) = (w.next().unwrap_or(""), w.next() == Some("1")); lock(&core.parts).push((host.into(), root, p)) } Some("d") => { let _ = std::fs::remove_file(p); } _ => {} } }
}
/// Kind, host, root, source, target, with a zero byte between: a path cannot hold one.
fn key(kind: &str, host: &str, root: bool, from: &str, to: &str) -> String { format!("{kind}\0{host}\0{}\0{from}\0{to}", root as u8) }
fn under(k: &str, host: &str, source: &str) -> bool { let w: Vec<&str> = k.split('\0').collect(); w.len() == 5 && w[1] == host && w[3].strip_prefix(source).is_some_and(|r| r.is_empty() || r.starts_with('/')) }
fn job() -> u64 { JOB.try_with(|j| *j).unwrap_or(0) }
pub(crate) fn check(core: &Core) -> Result<()> { if job() != 0 && lock(&core.stops).contains(&job()) { bail!("Cancelled") } Ok(()) }
fn ftp(e: russh_sftp::client::error::Error) -> anyhow::Error { let t = e.to_string(); if t.to_lowercase().contains("permission") { anyhow!("Permission denied") } else if t.to_lowercase().contains("no such file") { anyhow!("That file or folder does not exist") } else { anyhow!(t) } }
/// Takes away the half uploads that are not wanted any more.
async fn sweep(core: &Core, c: &Conn, root: bool, x: &SftpSession) {
    let left: Vec<String> = { let mut p = lock(&core.parts); let l = p.iter().filter(|p| p.0 == c.host.id && p.1 == root).map(|p| p.2.clone()).collect(); p.retain(|p| !(p.0 == c.host.id && p.1 == root)); l };
    for p in left { let _ = x.remove_file(p).await; }
}
async fn sftp(core: &Core, c: &Conn, root: bool) -> Result<Arc<SftpSession>> {
    let mut slot = c.sftp.lock().await; if let Some(x) = &slot[root as usize] && x.canonicalize("/").await.is_ok() { sweep(core, c, root, x).await; return Ok(x.clone()) }
    let ch = if root { c.as_root(core, "for p in /usr/libexec/openssh/sftp-server /usr/lib/openssh/sftp-server /usr/lib/ssh/sftp-server /usr/libexec/sftp-server; do [ -x $p ] && exec $p; done; exit 127").await? } else { let ch = c.h.channel_open_session().await?; ch.request_subsystem(true, "sftp").await?; ch };
    let x = Arc::new(// The library gives each request 10 seconds, which many reads in flight on a slow link cannot meet.
    tokio::time::timeout(std::time::Duration::from_secs(12), SftpSession::new_with_config(ch.into_stream(), russh_sftp::client::Config { request_timeout_secs: 90, ..Default::default() })).await.map_err(|_| anyhow!(NONE))?.map_err(|_| anyhow!(NONE))?);
    sweep(core, c, root, &x).await;
    slot[root as usize] = Some(x.clone()); Ok(x)
}
fn sort(v: &mut [V]) { v.sort_by_cached_key(|x| (x["dir"] != true, natural(s(x, "name")))) }
/// A sort key where f2 comes before f10: every run of digits is led by its length.
fn natural(name: &str) -> String {
    let (mut out, mut d) = (String::new(), String::new());
    for c in name.to_lowercase().chars().chain(['\0']) {
        if c.is_ascii_digit() { d.push(c); continue }
        if !d.is_empty() { let t = d.trim_start_matches('0'); out.push('0'); out.push(char::from_u32(t.len() as u32 + 1).unwrap_or('\u{d7ff}')); out.push_str(t); d.clear() }
        if c != '\0' { out.push(c) }
    }
    out
}
/// The name a file is written under until it is whole. A long name is shortened so it still fits in 255 bytes.
pub(crate) fn beside(path: &str, tag: &str) -> String {
    let at = path.rfind('/').map_or(0, |i| i + 1); let mut end = path.len().min(at + 200); while !path.is_char_boundary(end) { end -= 1 }
    format!("{}{tag}", &path[..end])
}
pub(crate) fn join(d: &str, n: &str) -> String { if d.ends_with('/') { format!("{d}{n}") } else { format!("{d}/{n}") } }
pub(crate) fn base(p: &str) -> &str { p.trim_end_matches('/').rsplit('/').next().unwrap_or(p) }
fn as_text(b: Vec<u8>) -> Result<String> { if b.contains(&0) { bail!("This is not a text file. Download it instead") } String::from_utf8(b).map_err(|_| anyhow!("This file is not plain text (UTF-8). Download it instead")) }
pub(crate) fn progress(core: &Core, name: &str, up: bool, n: u64, all: u64, last: &mut Instant, end: bool) { if end || last.elapsed().as_millis() > 200 { *last = Instant::now(); core.event(json!({"ev":"transfer","job":job(),"name":name,"up":up,"done":n,"size":all,"end":end})) } }

pub async fn call(core: &Arc<Core>, id: u32, cmd: &str, a: &V) -> Result<V> {
    let j = a["job"].as_u64().unwrap_or(0); let r = JOB.scope(j, AGAIN.scope(a["resume"] == true, run(core, id, cmd, a))).await; lock(&core.stops).remove(&j); r
}
async fn run(core: &Arc<Core>, id: u32, cmd: &str, a: &V) -> Result<V> {
    let conn = lock(&core.panes).get(&id).ok_or(anyhow!("Connect to a server first"))?.conn.clone(); let path = s(a, "path").to_string();
    let path = match path.strip_prefix('~') { Some(rest) if cmd == "ls" && (rest.is_empty() || rest.starts_with('/')) => { let home = match &conn { None => os::shown(&core.home), Some(c) if a["root"] == true => "/root".into(), Some(c) => match side(core, c, false).await? { Side::Sftp(f) => f.canonicalize(".").await.map_err(ftp)?, Side::Shell(_) => crate::ssh::exec(&c.h, "echo \"$HOME\"").await?.0.trim().lines().last().unwrap_or_default().to_string() } }; format!("{home}{rest}") } _ => path };
    if cmd == "copy" { // from one server to another, through a folder on this Mac that is removed again
        let to = lock(&core.panes).get(&(a["to"].as_u64().unwrap_or(0) as u32)).and_then(|p| p.conn.clone()).ok_or(anyhow!("The other server is not connected"))?; let from = conn.context("Copy starts on a server")?; let (f, t) = (side(core, &from, a["root"] == true).await?, side(core, &to, a["toRoot"] == true).await?);
        let tmp = std::env::temp_dir().join(format!("sshclient-{}", crate::nonce())); fs::create_dir(&tmp).await?; #[cfg(unix)] { use std::os::unix::fs::PermissionsExt; fs::set_permissions(&tmp, std::fs::Permissions::from_mode(0o700)).await?; }
        if cfg!(windows) && os::windows_name(base(&path)) != base(&path) { let _ = fs::remove_dir(&tmp).await; bail!("Windows cannot hold a file called {}. Rename it on the server first", base(&path)) }
        let at = tmp.join(base(&path)); let done = async { match &f { Side::Sftp(f) => take(core, f, ("", false), path.clone(), at.clone()).await?, Side::Shell(f) => f.take(path.clone(), &at).await? } match &t { Side::Sftp(t) => put(core, t, (&to.host.id, a["toRoot"] == true), at, s(a, "dir").into()).await, Side::Shell(t) => t.put(at, s(a, "dir").into()).await } }.await; let _ = fs::remove_dir_all(&tmp).await; return Ok(json!(done?)) }
    let Some(c) = conn else { return local(core, cmd, &path, a).await };
    let f = match side(core, &c, a["root"] == true).await? { Side::Sftp(f) => f, Side::Shell(sh) => return shell(core, &sh, cmd, path, a).await };
    Ok(match cmd {
        "ls" => { let p: String = f.canonicalize(if path.is_empty() { ".".to_string() } else { path }).await.map_err(ftp)?.to_string(); let mut v = vec![];
            for e in f.read_dir(p.clone()).await.map_err(ftp)? { let m = e.metadata(); let mut dir = m.is_dir(); let link = m.is_symlink(); if link { dir = f.metadata(join(&p, &e.file_name())).await.is_ok_and(|m| m.is_dir()) } v.push(json!({"name":e.file_name().to_string(),"dir":dir,"link":link,"size":m.size,"mode":m.permissions.map(|x| x & 0o7777),"uid":m.uid,"time":m.mtime})) } sort(&mut v); json!({"path":p,"files":v}) }
        "read" => { let m = f.metadata(path.clone()).await.map_err(ftp)?; if m.is_dir() { bail!("That is a folder") } if !m.is_regular() && m.permissions.is_some_and(|p| p & 0o170000 != 0) { bail!("That is not a regular file") } if m.size.unwrap_or(0) > EDIT_LIMIT { bail!("This file is larger than 2 MB. Download it instead") } let mut b = vec![]; f.open(path).await.map_err(ftp)?.take(EDIT_LIMIT + 1).read_to_end(&mut b).await?; json!({"text":as_text(b)?,"mode":m.permissions.map(|x| x & 0o7777),"uid":m.uid,"time":m.mtime}) }
        "write" => {
            // Opened again since? Then someone else changed it. Never overwrite silently.
            let old = f.metadata(path.clone()).await.ok(); if a["new"] == true && old.is_some() { bail!("That name is taken") } if a["force"] != true && let (Some(m), Some(t)) = (&old, a["time"].as_u64()) && m.mtime != Some(t as u32) { return Ok(json!({"changed":true})) }
            if old.is_some() && let Err(e) = f.open_with_flags(path.clone(), OpenFlags::WRITE).await { bail!("Not saved, the old file is unchanged: {}", ftp(e)) }
            // Written into the same file, so its links, ACLs, SELinux context and extra attributes stay. A copy of
            // the old content is kept beside it until the new one is fully written.
            let text = s(a, "text").as_bytes(); let tmp = beside(&path, &format!(".sshclient-{}", &crate::nonce()[..6])); let mut kept = None;
            if old.is_some() && let Ok(mut r) = f.open(path.clone()).await { let mut was = vec![]; r.read_to_end(&mut was).await?;
                match f.open_with_flags(tmp.clone(), OpenFlags::CREATE | OpenFlags::EXCLUDE | OpenFlags::WRITE).await {
                    Ok(mut h) => { private(&f, &tmp).await; let w = async { h.write_all(&was).await?; h.shutdown().await?; Ok::<_, anyhow::Error>(()) }.await; if let Err(e) = w { let _ = f.remove_file(tmp.clone()).await; return Err(e.context("Not saved, the old file is unchanged")) } kept = Some(was) }
                    Err(_) => {} } } // a folder that takes no new files
            let w = async { let mut h = f.create(path.clone()).await.map_err(ftp)?; h.write_all(text).await?; h.shutdown().await?; Ok::<_, anyhow::Error>(()) }.await;
            if let Err(e) = w {
                if let Some(was) = &kept { let back = async { let mut h = f.create(path.clone()).await.map_err(ftp)?; h.write_all(was).await?; h.shutdown().await?; Ok::<_, anyhow::Error>(()) }.await;
                    if back.is_err() { return Err(e.context(format!("Not saved. The old content is in {tmp}"))) } let _ = f.remove_file(tmp.clone()).await; }
                return Err(e.context("Not saved, the old file is unchanged")) }
            if kept.is_some() { let _ = f.remove_file(tmp).await; }
            let m = f.metadata(path).await.map_err(ftp)?; json!({"time":m.mtime}) }
        "mkdir" => { f.create_dir(path).await.map_err(ftp)?; V::Null }
        "rename" => { let to = s(a, "to").to_string(); if f.symlink_metadata(to.clone()).await.is_ok() { bail!("That name is taken") } f.rename(path, to).await.map_err(ftp)?; V::Null }
        "chmod" => { let mut m = f.metadata(path.clone()).await.map_err(ftp)?; let new = a["mode"].as_u64().context("no mode")? as u32 & 0o7777; m.permissions = Some(m.permissions.unwrap_or(0) & !0o7777 | new); m.size = None; m.uid = None; m.gid = None; m.atime = None; m.mtime = None; f.set_metadata(path, m).await.map_err(ftp)?; V::Null }
        "rm" => { if PROTECTED.contains(&path.trim_end_matches('/')) { bail!("This folder is protected in the app") } remove(&f, path).await?; V::Null }
        "upload" => { let dir = path; let mut n = 0; for p in a["files"].as_array().context("no files")?.iter().filter_map(|x| x.as_str()) { n += put(core, &f, (&c.host.id, a["root"] == true), os::path(p), dir.clone()).await?; }
            for p in a["files"].as_array().context("no files")?.iter().filter_map(|x| x.as_str()) { arrived(core, &c.host.id, p, &dir) } json!(n) }
        "download" => { let to = match s(a, "to") { "" => core.home.join("Downloads"), t => os::path(t) }; let mut at = vec![]; for p in a["files"].as_array().context("no files")?.iter().filter_map(|x| x.as_str()) { // A resumed download goes to the name it had, not to a new one beside it.
            let (who, name) = ((c.host.id.as_str(), a["root"] == true), key("n", &c.host.id, a["root"] == true, p, &to.to_string_lossy()));
            let before = lock(&core.halves).get(&name).and_then(|h| h.part.clone()).filter(|_| again());
            // Names that a cut download still has to arrive under are not given away.
            let reserved: std::collections::HashSet<String> = lock(&core.halves).iter().filter(|(k, _)| k.starts_with("n\0")).filter_map(|(_, h)| h.part.as_ref().map(|p| p.to_lowercase())).collect();
            let t = match before { Some(x) => {
                    // Something else has that name by now: the resumed file goes beside it, never over it.
                    let done = lock(&core.halves).get(&key("d", who.0, who.1, p, &x)).is_some_and(|h| h.part.is_none());
                    if done || !fs::metadata(&x).await.is_ok_and(|m| !m.is_dir()) { Promise(PathBuf::from(x)) } else { let t = promise(&to, base(p), &reserved); let mut h = lock(&core.halves); if let Some(half) = h.remove(&key("d", who.0, who.1, p, &x)) { h.insert(key("d", who.0, who.1, p, &t.0.to_string_lossy()), half); } t } }
                None => promise(&to, base(p), &reserved) };
            lock(&core.halves).insert(name, Half { part: Some(t.0.to_string_lossy().into_owned()), stamp: (0, 0) }); take(core, &f, who, p.to_string(), t.0.clone()).await?; at.push(os::shown(&t.0)) }
            for p in a["files"].as_array().context("no files")?.iter().filter_map(|x| x.as_str()) { arrived(core, &c.host.id, p, &to.to_string_lossy()) } json!(at) }
        _ => bail!("unknown") })
}
/// The same commands on a server without SFTP.
async fn shell(core: &Core, f: &Shell<'_>, cmd: &str, path: String, a: &V) -> Result<V> {
    Ok(match cmd {
        "ls" => { let (p, list) = f.list(&path).await?; let mut v: Vec<V> = list.iter().map(shellfs::row).collect(); sort(&mut v); json!({"path":p,"files":v}) }
        "read" => { let m = f.stat(&path).await?.context("That file or folder does not exist")?; if m.dir { bail!("That is a folder") } if m.size > EDIT_LIMIT { bail!("This file is larger than 2 MB. Download it instead") } json!({"text":as_text(f.read(&path, EDIT_LIMIT + 1).await?)?,"mode":m.mode,"uid":m.uid,"time":m.time}) }
        "write" => { let old = f.stat(&path).await?; if a["new"] == true && old.is_some() { bail!("That name is taken") } if a["force"] != true && let (Some(m), Some(t)) = (&old, a["time"].as_u64()) && m.time != t { return Ok(json!({"changed":true})) } f.write(&path, s(a, "text").as_bytes(), None).await?; json!({"time":f.stat(&path).await?.map(|m| m.time)}) }
        "mkdir" => { f.mkdir(&path).await?; V::Null }
        "rename" => { f.rename(&path, s(a, "to")).await?; V::Null }
        "chmod" => { f.chmod(&path, a["mode"].as_u64().context("no mode")? as u32 & 0o7777).await?; V::Null }
        "rm" => { if PROTECTED.contains(&path.trim_end_matches('/')) { bail!("This folder is protected in the app") } f.remove(&path).await?; V::Null }
        "upload" => { let mut n = 0; for p in a["files"].as_array().context("no files")?.iter().filter_map(|x| x.as_str()) { n += f.put(os::path(p), path.clone()).await? } json!(n) }
        "download" => { let to = match s(a, "to") { "" => core.home.join("Downloads"), t => os::path(t) }; let mut at = vec![]; for p in a["files"].as_array().context("no files")?.iter().filter_map(|x| x.as_str()) { let t = promise(&to, base(p), &Default::default()); f.take(p.to_string(), &t.0).await?; at.push(os::shown(&t.0)) } json!(at) }
        _ => bail!("unknown") })
}
async fn remove(f: &SftpSession, p: String) -> Result<()> { let m = f.symlink_metadata(p.clone()).await.map_err(ftp)?; if m.is_dir() && !m.is_symlink() { for e in f.read_dir(p.clone()).await.map_err(ftp)? { Box::pin(remove(f, join(&p, &e.file_name()))).await? } f.remove_dir(p).await.map_err(ftp) } else { f.remove_file(p).await.map_err(ftp) } }
async fn put(core: &Core, f: &SftpSession, who: (&str, bool), from: PathBuf, dir: String) -> Result<u32> {
    let name = from.file_name().context("no name")?.to_string_lossy().into_owned(); let mut to = join(&dir, &name); let m = fs::metadata(&from).await?;
    check(core)?;
    if m.is_dir() { if f.create_dir(to.clone()).await.is_ok() { #[cfg(unix)] { use std::os::unix::fs::PermissionsExt; if let Ok(mut x) = f.metadata(to.clone()).await { x.permissions = Some(x.permissions.unwrap_or(0) & !0o777 | m.permissions().mode() & 0o777 | 0o700); x.size = None; x.uid = None; x.gid = None; x.atime = None; x.mtime = None; let _ = f.set_metadata(to.clone(), x).await; } } } let mut n = 0; let mut d = fs::read_dir(&from).await?; while let Some(e) = d.next_entry().await? { if let Err(x) = fs::metadata(e.path()).await { if x.kind() == std::io::ErrorKind::NotFound { continue } return Err(x.into()) } n += Box::pin(put(core, f, who, e.path(), to.clone())).await? } return Ok(n) }
    // A symlink stays a symlink: the file it points to gets the new content.
    if f.metadata(to.clone()).await.is_ok_and(|m| m.is_dir()) { bail!("A folder with the name {name} is already there") }
    if f.symlink_metadata(to.clone()).await.is_ok_and(|m| m.is_symlink()) && let Ok(real) = f.canonicalize(to.clone()).await { to = real.to_string() }
    let id = key("u", who.0, who.1, &os::shown(&from), &to); let stamp = (m.len(), m.modified().ok().and_then(|t| t.duration_since(std::time::UNIX_EPOCH).ok()).map_or(0, |d| d.as_nanos() as u64));
    let mut r = fs::File::open(&from).await?; let (mut part, mut have) = (None, 0);
    let old = lock(&core.halves).remove(&id);
    match old {
        Some(h) if again() && h.stamp == stamp && h.part.is_none() && f.metadata(to.clone()).await.is_ok() => { lock(&core.halves).insert(id, h); return Ok(1) }
        Some(Half { part: Some(p), stamp: s }) => { if again() && s == stamp && let Ok(x) = f.metadata(p.clone()).await && let Ok(mut h) = f.open(p.clone()).await && let Some(k) = kept(&mut h, x.size.unwrap_or(0).saturating_sub(IN_FLIGHT), &mut r, m.len()).await { part = Some(p); have = k } else { let _ = f.remove_file(p).await; } }
        _ => {} }
    r.seek(SeekFrom::Start(have)).await?;
    let (part, mut w) = match part { Some(p) => { let mut w = f.open_with_flags(p.clone(), OpenFlags::WRITE).await.map_err(ftp)?; w.seek(SeekFrom::Start(have)).await?; (p, w) } None => { let p = beside(&to, &format!(".{}.part", &crate::nonce()[..6])); let w = f.create(p.clone()).await.map_err(ftp)?; private(f, &p).await; (p, w) } };
    let (mut b, mut n, mut t) = (vec![0; 256 << 10], have, Instant::now());
    let sent = async { loop { check(core)?; let k = r.read(&mut b).await?; if k == 0 { break } w.write_all(&b[..k]).await?; n += k as u64; progress(core, &name, true, n, m.len(), &mut t, false) } w.shutdown().await?; Ok::<_, anyhow::Error>(()) }.await;
    if let Err(e) = sent { progress(core, &name, true, n, m.len(), &mut t, true);
        // Stopped by hand, or nothing arrived: take it away. Cut off: keep it, so Resume can carry on.
        if check(core).is_err() || n == 0 { if f.remove_file(part.clone()).await.is_err() { lock(&core.parts).push((who.0.into(), who.1, part)) } return Err(e) }
        lock(&core.halves).insert(id, Half { part: Some(part), stamp }); return Err(e.context("The upload was cut off. Resume carries on where it stopped")) }
    let old = f.metadata(to.clone()).await.ok(); // An error is not "cannot": the server may have done it already, and removing the target then would lose both.
    let moved = match f.posix_rename(part.clone(), to.clone()).await { Ok(x) => x, Err(e) => { let e = ftp(e); if e.to_string() == "Permission denied" { let _ = f.remove_file(part).await; return Err(e) } lock(&core.halves).insert(id, Half { part: Some(part), stamp }); return Err(e.context("The upload was cut off. Resume carries on where it stopped")) } };
    if !moved { let _ = f.remove_file(to.clone()).await; if let Err(e) = f.rename(part.clone(), to.clone()).await { let e = ftp(e); if e.to_string() == "Permission denied" { let _ = f.remove_file(part).await; return Err(e) } lock(&core.halves).insert(id, Half { part: Some(part), stamp }); return Err(e.context("The upload was cut off. Resume carries on where it stopped")) } }
    // The old owner and group come back. Only root can do this, and it goes before the mode because chown clears bits.
    if let Some(o) = &old && let Ok(mut x) = f.metadata(to.clone()).await && (x.uid, x.gid) != (o.uid, o.gid) { x.uid = o.uid; x.gid = o.gid; x.permissions = None; x.size = None; x.atime = None; x.mtime = None; let _ = f.set_metadata(to.clone(), x).await; }
    { let mode = old.and_then(|m| m.permissions).unwrap_or(usual(&m)) & 0o7777; if let Ok(mut x) = f.metadata(to.clone()).await { x.permissions = Some(x.permissions.unwrap_or(0) & !0o7777 | mode); x.size = None; x.uid = None; x.gid = None; x.atime = None; x.mtime = None; let _ = f.set_metadata(to, x).await; } }
    lock(&core.halves).insert(id, Half { part: None, stamp });
    progress(core, &name, true, n, m.len(), &mut t, true); Ok(1)
}
/// The mode a new file gets on the server.
pub(crate) fn usual(m: &std::fs::Metadata) -> u32 {
    #[cfg(unix)] { use std::os::unix::fs::PermissionsExt; m.permissions().mode() & 0o777 }
    #[cfg(not(unix))] { let _ = m; 0o644 }
}
/// Mode, owner and time of a file on this computer. Windows has no mode or owner, so it gets the closest to them.
/// What the window is told. Windows has no permission numbers, so none are made up for it.
fn unix_mode(m: &std::fs::Metadata) -> Option<u32> { (!cfg!(windows)).then(|| facts(m).0) }
fn facts(m: &std::fs::Metadata) -> (u32, Option<u32>, i64) {
    #[cfg(unix)] { use std::os::unix::fs::MetadataExt; (m.mode() & 0o7777, Some(m.uid()), m.mtime()) }
    #[cfg(not(unix))] { let t = m.modified().ok().and_then(|t| t.duration_since(std::time::UNIX_EPOCH).ok()).map_or(0, |d| d.as_secs() as i64); (if m.is_dir() { 0o755 } else if m.permissions().readonly() { 0o444 } else { 0o644 }, None, t) }
}
/// Only the owner may read a file that is still being written. Its real mode is set afterwards.
async fn private(f: &SftpSession, path: &str) {
    if let Ok(mut x) = f.metadata(path.to_string()).await { x.permissions = Some(x.permissions.unwrap_or(0) & !0o7777 | 0o600); x.size = None; x.uid = None; x.gid = None; x.atime = None; x.mtime = None; let _ = f.set_metadata(path.to_string(), x).await; }
}
/// A file arrives with the permissions it had, so a private key stays private and a script stays runnable.
pub(crate) async fn keep_mode(at: &Path, mode: u32) {
    #[cfg(not(unix))] let _ = (at, mode);
    #[cfg(unix)] { use std::os::unix::fs::PermissionsExt; if mode & 0o777 != 0 { let _ = fs::set_permissions(at, std::fs::Permissions::from_mode(mode & 0o777 | 0o400)).await; } }
}
/// Names promised to a download that has not made its file yet.
static PROMISED: std::sync::Mutex<std::collections::BTreeSet<String>> = std::sync::Mutex::new(std::collections::BTreeSet::new());
struct Promise(PathBuf);
impl Drop for Promise { fn drop(&mut self) { lock(&PROMISED).remove(&self.0.to_string_lossy().to_lowercase()); } }
fn promise(d: &Path, n: &str, reserved: &std::collections::HashSet<String>) -> Promise { let mut held = lock(&PROMISED); let p = pick(d, n, |p| { let k = p.to_string_lossy().to_lowercase(); p.exists() || held.contains(&k) || reserved.contains(&k) }); held.insert(p.to_string_lossy().to_lowercase()); Promise(p) }
pub(crate) fn free(d: &Path, n: &str) -> PathBuf { pick(d, n, |p| p.exists()) }
fn pick(d: &Path, n: &str, taken: impl Fn(&Path) -> bool) -> PathBuf { let n = os::file_name(n); let p = d.join(&n); if !taken(&p) { return p } let (a, b) = match n.rsplit_once('.') { Some((a, b)) if !a.is_empty() => (a.to_string(), format!(".{b}")), _ => (n, String::new()) }; (2..).map(|i| d.join(format!("{a} {i}{b}"))).find(|p| !taken(p)).unwrap() }
/// `who` is the host and whether as root. An empty host means nothing is kept (a copy between two servers).
async fn take(core: &Core, f: &SftpSession, who: (&str, bool), from: String, to: PathBuf) -> Result<()> {
    let m = f.metadata(from.clone()).await.map_err(ftp)?; check(core)?;
    if !m.is_dir() && !m.is_regular() && m.permissions.is_some_and(|p| p & 0o170000 != 0) { bail!("{} is not a regular file", base(&from)) }
    if m.is_dir() { fs::create_dir_all(&to).await?; if let Some(p) = m.permissions { keep_mode(&to, p | 0o700).await } let mut seen = std::collections::HashSet::new(); for e in f.read_dir(from.clone()).await.map_err(ftp)? { let n = e.file_name().to_string(); if n.contains('/') || n == ".." { continue }
        let link = e.metadata().is_symlink();
        if link { if !f.metadata(join(&from, &n)).await.is_ok_and(|m| m.is_regular()) { continue } } else if !(e.metadata().is_dir() || e.metadata().is_regular()) { continue }
        let at = pick(&to, &n, |p| seen.contains(&base(&p.to_string_lossy()).to_lowercase())); seen.insert(base(&at.to_string_lossy()).to_lowercase());
        if let Err(x) = Box::pin(take(core, f, who, join(&from, &n), at)).await { if !n.contains('\u{fffd}') { return Err(x) } } } return Ok(()) }
    let (name, len) = (base(&from).to_string(), m.size.unwrap_or(0)); let id = key("d", who.0, who.1, &from, &to.to_string_lossy()); let stamp = (len, m.mtime.unwrap_or(0) as u64);
    let mut r = f.open(from).await.map_err(ftp)?; let (mut part, mut have) = (None, 0);
    let old = lock(&core.halves).remove(&id);
    match old {
        Some(h) if again() && h.stamp == stamp && h.part.is_none() && fs::metadata(&to).await.is_ok() => { lock(&core.halves).insert(id, h); return Ok(()) }
        Some(Half { part: Some(p), stamp: s }) => { if again() && s == stamp && let Ok(x) = fs::metadata(&p).await && let Ok(mut h) = fs::File::open(&p).await && let Some(k) = kept(&mut h, x.len(), &mut r, len).await { part = Some(PathBuf::from(p)); have = k } else { let _ = fs::remove_file(p).await; } }
        _ => {} }
    r.seek(SeekFrom::Start(have)).await?;
    let (part, mut w) = match part { Some(p) => { let mut w = fs::OpenOptions::new().write(true).open(&p).await?; w.seek(SeekFrom::Start(have)).await?; (p, w) } None => { let p = to.with_file_name(beside(&to.file_name().context("no name")?.to_string_lossy(), &format!(".{}.part", &crate::nonce()[..6]))); let w = fs::File::create(&p).await?; if let Some(x) = m.permissions { keep_mode(&p, x | 0o200).await } (p, w) } };
    let (mut b, mut n, mut t) = (vec![0; 256 << 10], have, Instant::now());
    let got = async { loop { check(core)?; let k = r.read(&mut b).await?; if k == 0 { break } w.write_all(&b[..k]).await?; n += k as u64; progress(core, &name, false, n, len, &mut t, false) } w.flush().await?; if n < len { bail!("The download was cut off") } if let Some(x) = m.permissions { keep_mode(&part, x).await } fs::rename(&part, &to).await?; Ok::<_, anyhow::Error>(()) }.await;
    progress(core, &name, false, n, len, &mut t, true);
    if let Err(e) = got { if who.0.is_empty() || check(core).is_err() || n == 0 { let _ = fs::remove_file(&part).await; return Err(e) }
        let _ = w.flush().await; lock(&core.halves).insert(id, Half { part: Some(part.to_string_lossy().into_owned()), stamp }); return Err(e.context("The download was cut off. Resume carries on where it stopped")) }
    if !who.0.is_empty() { lock(&core.halves).insert(id, Half { part: None, stamp }); } Ok(())
}
async fn local(core: &Core, cmd: &str, path: &str, a: &V) -> Result<V> {
    let p = if path.is_empty() { core.home.clone() } else { os::path(path) };
    #[cfg(windows)] if cmd == "ls" && path == "/" { return Ok(drives()) }
    Ok(match cmd {
        "ls" => { let p = fs::canonicalize(p).await?; let p = if cfg!(windows) { os::path(&os::shown(&p)) } else { p }; let mut d = fs::read_dir(&p).await?; let mut v = vec![]; while let Some(e) = d.next_entry().await? { let Ok(m) = e.metadata().await else { continue }; let dir = m.is_dir() || m.is_symlink() && fs::metadata(e.path()).await.is_ok_and(|m| m.is_dir()); v.push(json!({"name":e.file_name().to_string_lossy(),"dir":dir,"link":m.is_symlink(),"size":m.len(),"mode":unix_mode(&m),"uid":facts(&m).1,"time":facts(&m).2})) } sort(&mut v); json!({"path":os::shown(&p),"files":v}) }
        "read" => { let m = fs::metadata(&p).await?; if !m.is_file() && !m.is_dir() { bail!("That is not a regular file") } if m.len() > EDIT_LIMIT { bail!("This file is larger than 2 MB") } json!({"text":as_text(fs::read(&p).await?)?,"mode":unix_mode(&m),"uid":facts(&m).1,"time":facts(&m).2}) }
        "write" => { if a["new"] == true && p.exists() { bail!("That name is taken") } if a["force"] != true && let (Ok(m), Some(t)) = (fs::metadata(&p).await, a["time"].as_i64()) && facts(&m).2 != t { return Ok(json!({"changed":true})) } fs::write(&p, s(a, "text")).await?; json!({"time":facts(&fs::metadata(&p).await?).2}) }
        "mkdir" => { fs::create_dir(p).await?; V::Null } "rename" => { let to = os::path(s(a, "to")); // on the Mac "Notes" and "notes" are one file, so changing capitals must be let through
            #[cfg(unix)] let same = { use std::os::unix::fs::MetadataExt; match (std::fs::symlink_metadata(&p), std::fs::symlink_metadata(&to)) { (Ok(x), Ok(y)) => (x.dev(), x.ino()) == (y.dev(), y.ino()), _ => false } };
            #[cfg(not(unix))] let same = p.to_string_lossy().to_lowercase() == to.to_string_lossy().to_lowercase();
            if !same && to.exists() { bail!("That name is taken") } fs::rename(p, to).await?; V::Null }
        _ => bail!(if cfg!(windows) { "Use Explorer for this on your PC" } else { "Use Finder for this on your Mac" }) })
}
/// "/" on Windows: the drives.
#[cfg(windows)]
fn drives() -> V { json!({"path":"/","files":('A'..='Z').filter(|c| Path::new(&format!("{c}:\\")).exists()).map(|c| json!({"name":format!("{c}:"),"dir":true,"link":false,"size":0,"mode":0o755,"uid":null,"time":0})).collect::<Vec<_>>()}) }

#[cfg(all(test, windows))]
mod windows_tests {
    use super::*;
    /// A name chosen by a server never leads out of the folder a download goes to.
    #[test] fn a_download_stays_in_its_folder() {
        let d = std::env::temp_dir().join(format!("hatch-dl-{}", crate::nonce())); std::fs::create_dir_all(&d).unwrap();
        for n in [r"..\..\evil.txt", "../evil.txt", r"C:\evil.txt", "a:stream", "NUL", "trailing. "] {
            let p = free(&d, n); assert_eq!(p.parent(), Some(d.as_path()), "{n}"); std::fs::write(&p, b"x").unwrap_or_else(|e| panic!("{n} as {p:?}: {e}")); assert!(p.is_file(), "{n}");
        }
        assert_eq!(std::fs::read_dir(&d).unwrap().count(), 6);
        let _ = std::fs::remove_dir_all(d);
    }
}
#[cfg(test)]
#[path = "unit/files.rs"]
mod unit;
