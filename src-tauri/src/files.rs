//! Files on a server as you or as root, and files on this Mac.
use crate::{Core, lock, s, ssh::Conn};
use anyhow::{Context, Result, anyhow, bail};
use russh_sftp::{client::SftpSession, protocol::OpenFlags};
use serde_json::{Value as V, json};
use std::{path::{Path, PathBuf}, sync::Arc, time::Instant};
use tokio::{fs, io::{AsyncReadExt, AsyncWriteExt}};

const EDIT_LIMIT: u64 = 2 << 20;
fn ftp(e: russh_sftp::client::error::Error) -> anyhow::Error { let t = e.to_string(); if t.to_lowercase().contains("permission") { anyhow!("Permission denied") } else if t.to_lowercase().contains("no such file") { anyhow!("That file or folder does not exist") } else { anyhow!(t) } }
async fn sftp(core: &Core, c: &Conn, root: bool) -> Result<Arc<SftpSession>> {
    let mut slot = c.sftp.lock().await; if let Some(x) = &slot[root as usize] && x.canonicalize("/").await.is_ok() { return Ok(x.clone()) }
    let ch = if root { c.as_root(core, "for p in /usr/libexec/openssh/sftp-server /usr/lib/openssh/sftp-server /usr/lib/ssh/sftp-server /usr/libexec/sftp-server; do [ -x $p ] && exec $p; done; exit 127").await? } else { let ch = c.h.channel_open_session().await?; ch.request_subsystem(true, "sftp").await?; ch };
    let x = Arc::new(tokio::time::timeout(std::time::Duration::from_secs(12), SftpSession::new(ch.into_stream())).await.map_err(|_| anyhow!("This server has no file access"))?.map_err(|_| anyhow!("This server has no file access"))?); slot[root as usize] = Some(x.clone()); Ok(x)
}
fn sort(v: &mut [V]) { v.sort_by_cached_key(|x| (x["dir"] != true, s(x, "name").to_lowercase())) }
fn join(d: &str, n: &str) -> String { if d.ends_with('/') { format!("{d}{n}") } else { format!("{d}/{n}") } }
fn base(p: &str) -> &str { p.trim_end_matches('/').rsplit('/').next().unwrap_or(p) }
fn as_text(b: Vec<u8>) -> Result<String> { if b.contains(&0) { bail!("This is not a text file. Download it instead") } String::from_utf8(b).map_err(|_| anyhow!("This file is not plain text (UTF-8). Download it instead")) }
fn progress(core: &Core, name: &str, up: bool, n: u64, all: u64, last: &mut Instant, end: bool) { if end || last.elapsed().as_millis() > 200 { *last = Instant::now(); core.event(json!({"ev":"transfer","name":name,"up":up,"done":n,"size":all,"end":end})) } }

pub async fn call(core: &Arc<Core>, id: u32, cmd: &str, a: &V) -> Result<V> {
    let conn = lock(&core.panes).get(&id).ok_or(anyhow!("Connect to a server first"))?.conn.clone(); let path = s(a, "path").to_string();
    if cmd == "copy" { // from one server to another, through a folder on this Mac that is removed again
        let to = lock(&core.panes).get(&(a["to"].as_u64().unwrap_or(0) as u32)).and_then(|p| p.conn.clone()).ok_or(anyhow!("The other server is not connected"))?; let from = conn.context("Copy starts on a server")?; let (f, t) = (sftp(core, &from, a["root"] == true).await?, sftp(core, &to, a["toRoot"] == true).await?);
        let tmp = std::env::temp_dir().join(format!("sshclient-{}", crate::nonce())); fs::create_dir(&tmp).await?; #[cfg(unix)] { use std::os::unix::fs::PermissionsExt; fs::set_permissions(&tmp, std::fs::Permissions::from_mode(0o700)).await?; }
        let at = tmp.join(base(&path)); let done = async { take(core, &f, path.clone(), at.clone()).await?; put(core, &t, at, s(a, "dir").into()).await }.await; let _ = fs::remove_dir_all(&tmp).await; return Ok(json!(done?)) }
    let Some(c) = conn else { return local(core, cmd, &path, a).await }; let f = sftp(core, &c, a["root"] == true).await?;
    Ok(match cmd {
        "ls" => { let p: String = f.canonicalize(if path.is_empty() { ".".to_string() } else { path }).await.map_err(ftp)?.to_string(); let mut v = vec![];
            for e in f.read_dir(p.clone()).await.map_err(ftp)? { let m = e.metadata(); let mut dir = m.is_dir(); let link = m.is_symlink(); if link { dir = f.metadata(join(&p, &e.file_name())).await.is_ok_and(|m| m.is_dir()) } v.push(json!({"name":e.file_name().to_string(),"dir":dir,"link":link,"size":m.size,"mode":m.permissions.map(|x| x & 0o7777),"uid":m.uid,"time":m.mtime})) } sort(&mut v); json!({"path":p,"files":v}) }
        "read" => { let m = f.metadata(path.clone()).await.map_err(ftp)?; if m.is_dir() { bail!("That is a folder") } if m.size.unwrap_or(0) > EDIT_LIMIT { bail!("This file is larger than 2 MB. Download it instead") } let mut b = vec![]; f.open(path).await.map_err(ftp)?.take(EDIT_LIMIT + 1).read_to_end(&mut b).await?; json!({"text":as_text(b)?,"mode":m.permissions.map(|x| x & 0o7777),"uid":m.uid,"time":m.mtime}) }
        "write" => {
            // Opened again since? Then someone else changed it. Never overwrite silently.
            let old = f.metadata(path.clone()).await.ok(); if a["new"] == true && old.is_some() { bail!("That name is taken") } if a["force"] != true && let (Some(m), Some(t)) = (&old, a["time"].as_u64()) && m.mtime != Some(t as u32) { return Ok(json!({"changed":true})) }
            let link = f.symlink_metadata(path.clone()).await.is_ok_and(|m| m.is_symlink()); let text = s(a, "text").as_bytes(); let tmp = format!("{path}.sshclient-{}", &crate::nonce()[..6]);
            // A new file with the same mode and owner takes the old one's place, so a lost connection never leaves half a file.
            let swapped = match &old { Some(m) if !link => { let made = async { let mut h = f.open_with_flags(tmp.clone(), OpenFlags::CREATE | OpenFlags::EXCLUDE | OpenFlags::WRITE).await.map_err(ftp)?; h.write_all(text).await?; h.shutdown().await?; let mut n = f.metadata(tmp.clone()).await.map_err(ftp)?; if (n.uid, n.gid) != (m.uid, m.gid) && a["root"] != true { bail!("other owner") } n.permissions = m.permissions; n.uid = m.uid; n.gid = m.gid; n.size = None; n.atime = None; n.mtime = None; f.set_metadata(tmp.clone(), n).await.map_err(ftp)?; if !f.posix_rename(tmp.clone(), path.clone()).await.map_err(ftp)? { bail!("no atomic rename") } Ok::<_, anyhow::Error>(()) }.await; if made.is_err() { let _ = f.remove_file(tmp).await; } made.is_ok() } _ => false };
            if !swapped { let mut h = f.create(path.clone()).await.map_err(ftp)?; h.write_all(text).await?; h.shutdown().await?; } let m = f.metadata(path).await.map_err(ftp)?; json!({"time":m.mtime}) }
        "mkdir" => { f.create_dir(path).await.map_err(ftp)?; V::Null }
        "rename" => { let to = s(a, "to").to_string(); if f.symlink_metadata(to.clone()).await.is_ok() { bail!("That name is taken") } f.rename(path, to).await.map_err(ftp)?; V::Null }
        "chmod" => { let mut m = f.metadata(path.clone()).await.map_err(ftp)?; let new = a["mode"].as_u64().context("no mode")? as u32 & 0o7777; m.permissions = Some(m.permissions.unwrap_or(0) & !0o7777 | new); m.size = None; m.uid = None; m.gid = None; m.atime = None; m.mtime = None; f.set_metadata(path, m).await.map_err(ftp)?; V::Null }
        "rm" => { if ["", "/", "/etc", "/usr", "/var", "/bin", "/boot", "/home", "/root", "/lib", "/opt"].contains(&path.trim_end_matches('/')) { bail!("This folder is protected in the app") } remove(&f, path).await?; V::Null }
        "upload" => { let dir = path; let mut n = 0; for p in a["files"].as_array().context("no files")?.iter().filter_map(|x| x.as_str()) { n += put(core, &f, PathBuf::from(p), dir.clone()).await? } json!(n) }
        "download" => { let to = match s(a, "to") { "" => core.home.join("Downloads"), t => PathBuf::from(t) }; let mut at = vec![]; for p in a["files"].as_array().context("no files")?.iter().filter_map(|x| x.as_str()) { let t = free(&to, base(p)); take(core, &f, p.to_string(), t.clone()).await?; at.push(t) } json!(at) }
        _ => bail!("unknown") })
}
async fn remove(f: &SftpSession, p: String) -> Result<()> { let m = f.symlink_metadata(p.clone()).await.map_err(ftp)?; if m.is_dir() && !m.is_symlink() { for e in f.read_dir(p.clone()).await.map_err(ftp)? { Box::pin(remove(f, join(&p, &e.file_name()))).await? } f.remove_dir(p).await.map_err(ftp) } else { f.remove_file(p).await.map_err(ftp) } }
async fn put(core: &Core, f: &SftpSession, from: PathBuf, dir: String) -> Result<u32> {
    let name = from.file_name().context("no name")?.to_string_lossy().into_owned(); let mut to = join(&dir, &name); let m = fs::metadata(&from).await?;
    if m.is_dir() { let _ = f.create_dir(to.clone()).await; let mut n = 0; let mut d = fs::read_dir(&from).await?; while let Some(e) = d.next_entry().await? { n += Box::pin(put(core, f, e.path(), to.clone())).await? } return Ok(n) }
    // A symlink stays a symlink: the file it points to gets the new content.
    if f.symlink_metadata(to.clone()).await.is_ok_and(|m| m.is_symlink()) && let Ok(real) = f.canonicalize(to.clone()).await { to = real.to_string() }
    let part = format!("{to}.part"); let (mut r, mut w) = (fs::File::open(&from).await?, f.create(part.clone()).await.map_err(ftp)?); let (mut b, mut n, mut t) = (vec![0; 256 << 10], 0u64, Instant::now());
    loop { let k = r.read(&mut b).await?; if k == 0 { break } w.write_all(&b[..k]).await?; n += k as u64; progress(core, &name, true, n, m.len(), &mut t, false) } w.shutdown().await?;
    let old = f.metadata(to.clone()).await.ok(); if !f.posix_rename(part.clone(), to.clone()).await.unwrap_or(false) { let _ = f.remove_file(to.clone()).await; f.rename(part, to.clone()).await.map_err(ftp)? }
    // The old owner and group come back. Only root can do this, and it goes before the mode because chown clears bits.
    if let Some(o) = &old && let Ok(mut x) = f.metadata(to.clone()).await && (x.uid, x.gid) != (o.uid, o.gid) { x.uid = o.uid; x.gid = o.gid; x.permissions = None; x.size = None; x.atime = None; x.mtime = None; let _ = f.set_metadata(to.clone(), x).await; }
    #[cfg(unix)] { use std::os::unix::fs::PermissionsExt; let mode = old.and_then(|m| m.permissions).unwrap_or(m.permissions().mode()) & 0o777; if let Ok(mut x) = f.metadata(to.clone()).await { x.permissions = Some(x.permissions.unwrap_or(0) & !0o777 | mode); x.size = None; x.uid = None; x.gid = None; x.atime = None; x.mtime = None; let _ = f.set_metadata(to, x).await; } }
    progress(core, &name, true, n, m.len(), &mut t, true); Ok(1)
}
fn free(d: &Path, n: &str) -> PathBuf { let n = n.replace(['/', '\0'], "_"); let p = d.join(&n); if !p.exists() { return p } let (a, b) = match n.rsplit_once('.') { Some((a, b)) if !a.is_empty() => (a.to_string(), format!(".{b}")), _ => (n, String::new()) }; (2..).map(|i| d.join(format!("{a} {i}{b}"))).find(|p| !p.exists()).unwrap() }
async fn take(core: &Core, f: &SftpSession, from: String, to: PathBuf) -> Result<()> {
    let m = f.metadata(from.clone()).await.map_err(ftp)?;
    if m.is_dir() { fs::create_dir_all(&to).await?; for e in f.read_dir(from.clone()).await.map_err(ftp)? { let n = e.file_name().to_string(); if n.contains('/') || n == ".." { continue } if e.metadata().is_symlink() { continue } Box::pin(take(core, f, join(&from, &n), to.join(&n))).await? } return Ok(()) }
    let name = base(&from).to_string(); let part = to.with_file_name(format!("{}.part", to.file_name().unwrap().to_string_lossy())); let (mut r, mut w) = (f.open(from).await.map_err(ftp)?, fs::File::create(&part).await?); let (mut b, mut n, mut t) = (vec![0; 256 << 10], 0u64, Instant::now());
    loop { let k = r.read(&mut b).await?; if k == 0 { break } w.write_all(&b[..k]).await?; n += k as u64; progress(core, &name, false, n, m.size.unwrap_or(0), &mut t, false) } w.flush().await?; fs::rename(part, to).await?; progress(core, &name, false, n, m.size.unwrap_or(0), &mut t, true); Ok(())
}
async fn local(core: &Core, cmd: &str, path: &str, a: &V) -> Result<V> {
    #[cfg(unix)] use std::os::unix::fs::MetadataExt; let p = if path.is_empty() { core.home.clone() } else { PathBuf::from(path) };
    Ok(match cmd {
        "ls" => { let p = fs::canonicalize(p).await?; let mut d = fs::read_dir(&p).await?; let mut v = vec![]; while let Some(e) = d.next_entry().await? { let Ok(m) = e.metadata().await else { continue }; let dir = m.is_dir() || m.is_symlink() && fs::metadata(e.path()).await.is_ok_and(|m| m.is_dir()); v.push(json!({"name":e.file_name().to_string_lossy(),"dir":dir,"link":m.is_symlink(),"size":m.len(),"mode":m.mode() & 0o7777,"uid":m.uid(),"time":m.mtime()})) } sort(&mut v); json!({"path":p,"files":v}) }
        "read" => { let m = fs::metadata(&p).await?; if m.len() > EDIT_LIMIT { bail!("This file is larger than 2 MB") } json!({"text":as_text(fs::read(&p).await?)?,"mode":m.mode() & 0o7777,"uid":m.uid(),"time":m.mtime()}) }
        "write" => { if a["new"] == true && p.exists() { bail!("That name is taken") } if a["force"] != true && let (Ok(m), Some(t)) = (fs::metadata(&p).await, a["time"].as_i64()) && m.mtime() != t { return Ok(json!({"changed":true})) } fs::write(&p, s(a, "text")).await?; json!({"time":fs::metadata(&p).await?.mtime()}) }
        "mkdir" => { fs::create_dir(p).await?; V::Null } "rename" => { if Path::new(s(a, "to")).exists() { bail!("That name is taken") } fs::rename(p, s(a, "to")).await?; V::Null }
        _ => bail!("Use Finder for this on your Mac") })
}
