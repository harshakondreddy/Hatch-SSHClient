//! Files over plain commands, for servers without SFTP ("SCP" in the app). A file is read with cat and written
//! beside its place first; it takes that place only when every byte arrived, so a cut line never leaves half a file.
use crate::{Core, files, nonce, os, ssh::{Conn, quote}};
use anyhow::{Result, anyhow, bail};
use russh::{Channel, ChannelMsg, client};
use serde_json::{Value as V, json};
use std::{path::{Path, PathBuf}, time::Instant};
use tokio::{fs, io::{AsyncReadExt, AsyncWriteExt}};

pub struct Shell<'a> { pub core: &'a Core, pub conn: &'a Conn, pub root: bool }
pub struct Entry { pub name: String, pub dir: bool, pub link: bool, pub special: bool, pub size: u64, pub mode: u32, pub uid: u32, pub time: u64 }

fn why(code: u32, err: &str) -> anyhow::Error {
    let l = err.to_lowercase();
    if l.contains("permission denied") { anyhow!("Permission denied") } else if l.contains("no such file") { anyhow!("That file or folder does not exist") } else if code == 9 { anyhow!("The upload was cut off. The old file is unchanged") } else if code == 255 && err.trim().is_empty() { anyhow!("The connection was lost") } else if err.trim().is_empty() { anyhow!("The server could not do that (code {code})") } else { anyhow!("{}", err.trim()) }
}
impl Shell<'_> {
    async fn start(&self, script: &str) -> Result<Channel<client::Msg>> {
        let cmd = format!("sh -c {}", quote(script));
        if self.root { return self.conn.as_root(self.core, &cmd).await }
        let ch = self.conn.h.channel_open_session().await?; ch.exec(true, cmd).await?; Ok(ch)
    }
    /// Runs a script and returns what it printed.
    pub async fn run(&self, script: &str) -> Result<Vec<u8>> {
        let mut ch = self.start(script).await?; let (mut o, mut e, mut code) = (vec![], vec![], None);
        while let Some(m) = ch.wait().await { match m { ChannelMsg::Data { data } => { if o.len() < 8 << 20 { o.extend_from_slice(&data) } } ChannelMsg::ExtendedData { data, .. } => { if e.len() < 4096 { e.extend_from_slice(&data) } } ChannelMsg::ExitStatus { exit_status } => code = Some(exit_status), _ => {} } }
        match code { Some(0) => Ok(o), c => Err(why(c.unwrap_or(255), &String::from_utf8_lossy(&e))) }
    }
    async fn text(&self, script: &str) -> Result<String> { Ok(String::from_utf8_lossy(&self.run(script).await?).into_owned()) }
    /// Whether the path is there, and what it is: (is a folder, is a link, mode, size, owner, changed).
    pub async fn stat(&self, p: &str) -> Result<Option<Entry>> {
        let q = quote(p); let t = self.text(&format!("p={q}; [ -e \"$p\" ] || [ -L \"$p\" ] || exit 0; d=0; [ -d \"$p\" ] && d=1; l=0; [ -L \"$p\" ] && l=1; s=$(stat -L -c '%a|%s|%u|%Y' -- \"$p\" 2>/dev/null || stat -c '%a|%s|%u|%Y' -- \"$p\"); echo \"$d|$l|$s\"")).await?;
        let f: Vec<&str> = t.trim().split('|').collect(); if f.len() < 6 { return Ok(None) }
        Ok(Some(Entry { name: p.into(), dir: f[0] == "1", link: f[1] == "1", special: false, mode: u32::from_str_radix(f[2], 8).unwrap_or(0), size: f[3].parse().unwrap_or(0), uid: f[4].parse().unwrap_or(0), time: f[5].parse().unwrap_or(0) }))
    }
    pub async fn list(&self, path: &str) -> Result<(String, Vec<Entry>)> {
        let cd = if path.is_empty() { String::new() } else { format!("cd -- {} || exit 1; ", quote(path)) };
        // Every record ends in a zero byte, so names with line breaks stay whole. find, not *, for very large folders.
        let script = r#"printf '%s\0' "$PWD"; export LC_ALL=C; if stat --printf '' . 2>/dev/null; then find . -mindepth 1 -maxdepth 1 -exec stat --printf '%F|%a|%s|%u|%Y|%n\0' {} + 2>/dev/null; else find . -mindepth 1 -maxdepth 1 -exec sh -c 'for f; do s=$(stat -c "%F|%a|%s|%u|%Y" -- "$f") && printf "%s|%s\0" "$s" "$f"; done' sh {} + 2>/dev/null; fi; find . -mindepth 1 -maxdepth 1 -type l -exec sh -c 'for f; do [ -d "$f" ] && printf "LINKDIR|%s\0" "$f"; done' sh {} +; :"#;
        let t = self.text(&format!("{cd}{script}")).await?;
        let mut it = t.split('\0'); let at = it.next().filter(|x| !x.is_empty()).unwrap_or("/").to_string(); let (mut v, mut dirs): (Vec<Entry>, Vec<&str>) = (vec![], vec![]);
        let short = |n: &'_ str| -> String { n.strip_prefix("./").unwrap_or(n).to_string() };
        for l in it { if let Some(n) = l.strip_prefix("LINKDIR|") { dirs.push(n.strip_prefix("./").unwrap_or(n)); continue }
            let f: Vec<&str> = l.splitn(6, '|').collect(); if f.len() < 6 { continue }
            v.push(Entry { dir: f[0] == "directory", link: f[0] == "symbolic link", special: !(f[0] == "directory" || f[0] == "symbolic link" || f[0].starts_with("regular")), mode: u32::from_str_radix(f[1], 8).unwrap_or(0), size: f[2].parse().unwrap_or(0), uid: f[3].parse().unwrap_or(0), time: f[4].parse().unwrap_or(0), name: short(f[5]) }) }
        for e in &mut v { if e.link && dirs.contains(&e.name.as_str()) { e.dir = true } }
        Ok((at, v))
    }
    pub async fn read(&self, p: &str, limit: u64) -> Result<Vec<u8>> { self.run(&format!("p={}; [ -f \"$p\" ] || {{ echo 'That is not a regular file' >&2; exit 1; }}; head -c {limit} -- \"$p\"", quote(p))).await }

    /// Sends bytes to `script`, which reads them on its input. The script's exit code says whether it worked.
    async fn feed<R: tokio::io::AsyncRead + Unpin>(&self, script: &str, mut from: R, mut step: impl FnMut(u64)) -> Result<()> {
        let (mut rd, wr) = self.start(script).await?.split();
        let mut answer = tokio::spawn(async move { let (mut e, mut code) = (vec![], None); while let Some(m) = rd.wait().await { match m { ChannelMsg::ExtendedData { data, .. } => { if e.len() < 4096 { e.extend_from_slice(&data) } } ChannelMsg::ExitStatus { exit_status } => code = Some(exit_status), _ => {} } } (code, String::from_utf8_lossy(&e).into_owned()) });
        let mut b = vec![0; 32 << 10]; let mut n = 0u64;
        let early = {
            let send = async { loop { files::check(self.core)?; let k = from.read(&mut b).await?; if k == 0 { break } wr.data_bytes(b[..k].to_vec()).await?; n += k as u64; step(n) } wr.eof().await?; Ok::<_, anyhow::Error>(()) };
            tokio::pin!(send);
            // The script may give up before it read everything (no permission, say): then sending would wait for ever.
            loop { tokio::select! { r = &mut send => break r.map(|_| None), a = &mut answer => break Ok(Some(a)), _ = tokio::time::sleep(std::time::Duration::from_millis(300)) => if let Err(e) = files::check(self.core) { break Err(e) } } }
        };
        let done = match early { Err(e) => { let _ = wr.close().await; answer.abort(); return Err(e) } Ok(Some(a)) => { let _ = wr.close().await; Ok(a) } Ok(None) => tokio::time::timeout(std::time::Duration::from_secs(60), answer).await };
        match done { Ok(Ok((Some(0), _))) => Ok(()), Ok(Ok((c, e))) => Err(why(c.unwrap_or(255), &e)), _ => bail!("The server did not say whether the file arrived") }
    }
    /// The script that receives `len` bytes for `path`: into a part file first, then into place. An existing file
    /// keeps its owner and mode, and a link stays a link.
    fn receive(path: &str, len: u64, mode: Option<u32>) -> String {
        let (p, part) = (quote(path), quote(&files::beside(path, &format!(".{}.part", &nonce()[..6]))));
        // The part file is private; a new file then gets the mode asked for, or the usual one for this user.
        let new = mode.map_or_else(|| format!("; chmod $(printf %o $((0666 & ~$u))) {p}"), |m| format!("; chmod {m:o} {p}"));
        format!("p={p}; t={part}; [ -d \"$p\" ] && {{ echo 'A folder with that name is already there' >&2; exit 7; }}; [ -e \"$p\" ] && [ ! -w \"$p\" ] && {{ echo 'Permission denied' >&2; exit 1; }}; u=$(umask); umask 077; cat > \"$t\" && [ $(wc -c < \"$t\") -eq {len} ] || {{ rm -f -- \"$t\"; exit 9; }}; if [ -e \"$p\" ]; then o=$t.old; cp -- \"$p\" \"$o\" || {{ rm -f -- \"$t\" \"$o\"; echo 'Not enough room to replace the file safely' >&2; exit 8; }}; cat \"$t\" > \"$p\"; r=$?; if [ $r -eq 0 ]; then rm -f -- \"$o\"; else cat \"$o\" > \"$p\" && rm -f -- \"$o\"; fi; rm -f -- \"$t\"; exit $r; else mv -f -- \"$t\" \"$p\"{new}; fi")
    }
    pub async fn write(&self, path: &str, data: &[u8], new_mode: Option<u32>) -> Result<()> { self.feed(&Self::receive(path, data.len() as u64, new_mode), data, |_| {}).await }
    pub async fn mkdir(&self, p: &str) -> Result<()> { self.run(&format!("mkdir -- {}", quote(p))).await.map(|_| ()) }
    pub async fn rename(&self, from: &str, to: &str) -> Result<()> { if self.stat(to).await?.is_some() { bail!("That name is taken") } self.run(&format!("mv -- {} {}", quote(from), quote(to))).await.map(|_| ()) }
    pub async fn chmod(&self, p: &str, mode: u32) -> Result<()> { self.run(&format!("chmod {mode:o} {}", quote(p))).await.map(|_| ()) }
    pub async fn remove(&self, p: &str) -> Result<()> { self.run(&format!("rm -rf -- {}", quote(p))).await.map(|_| ()) }

    pub async fn put(&self, from: PathBuf, dir: String) -> Result<u32> {
        let name = from.file_name().ok_or(anyhow!("no name"))?.to_string_lossy().into_owned(); let to = files::join(&dir, &name); let m = fs::metadata(&from).await?;
        files::check(self.core)?;
        if m.is_dir() { let q = quote(&to); let _ = self.run(&format!("[ -d {q} ] || {{ mkdir -p -- {q} && chmod {:o} {q}; }}", files::usual(&m) & 0o777 | 0o700)).await?; let mut n = 0; let mut d = fs::read_dir(&from).await?; while let Some(e) = d.next_entry().await? { if let Err(x) = fs::metadata(e.path()).await { if x.kind() == std::io::ErrorKind::NotFound { continue } return Err(x.into()) } n += Box::pin(self.put(e.path(), to.clone())).await? } return Ok(n) }
        #[cfg(unix)] let mode = { use std::os::unix::fs::PermissionsExt; Some(m.permissions().mode() & 0o777) };
        #[cfg(not(unix))] let mode = None;
        let mut t = Instant::now(); let (core, len, mut n) = (self.core, m.len(), 0);
        let r = self.feed(&Self::receive(&to, len, mode), fs::File::open(&from).await?, |k| { n = k; files::progress(core, &name, true, k, len, &mut t, false) }).await;
        files::progress(core, &name, true, n, len, &mut t, true); r.map(|_| 1)
    }
    pub async fn take(&self, from: String, to: &Path) -> Result<()> {
        let m = self.stat(&from).await?.ok_or(anyhow!("That file or folder does not exist"))?; files::check(self.core)?;
        if m.dir { fs::create_dir_all(to).await?; files::keep_mode(to, m.mode | 0o700).await; let mut seen = std::collections::HashSet::new(); for e in self.list(&from).await?.1 { if e.name.contains('/') || e.name == ".." || e.special || e.link && e.dir { continue }
            let name = os::file_name(&e.name); let mut at = to.join(&name); if !seen.insert(name.to_lowercase()) { at = files::free(to, &name) }
            if let Err(x) = Box::pin(self.take(files::join(&from, &e.name), &at)).await { if !(e.link || e.name.contains('\u{fffd}')) { return Err(x) } } } return Ok(()) }
        self.run(&format!("[ -f {} ] || {{ echo 'That is not a regular file' >&2; exit 1; }}", quote(&from))).await?;
        let name = files::base(&from).to_string(); let part = to.with_file_name(files::beside(&to.file_name().ok_or(anyhow!("no name"))?.to_string_lossy(), &format!(".{}.part", &nonce()[..6])));
        let mut ch = self.start(&format!("cat -- {}", quote(&from))).await?; let mut w = fs::File::create(&part).await?; files::keep_mode(&part, m.mode).await; let (mut n, mut t, mut code, mut err) = (0u64, Instant::now(), None, vec![]);
        let got: Result<()> = async {
            loop { files::check(self.core)?; let Ok(next) = tokio::time::timeout(std::time::Duration::from_millis(300), ch.wait()).await else { continue }; let Some(msg) = next else { break }; match msg { ChannelMsg::Data { data } => { w.write_all(&data).await?; n += data.len() as u64; files::progress(self.core, &name, false, n, m.size, &mut t, false) } ChannelMsg::ExtendedData { data, .. } => { if err.len() < 4096 { err.extend_from_slice(&data) } } ChannelMsg::ExitStatus { exit_status } => code = Some(exit_status), _ => {} } }
            w.flush().await?; if code != Some(0) { return Err(why(code.unwrap_or(255), &String::from_utf8_lossy(&err))) } if n < m.size { bail!("The download was cut off") } fs::rename(&part, to).await?; Ok(())
        }.await;
        files::progress(self.core, &name, false, n, m.size, &mut t, true);
        if got.is_err() { let _ = ch.close().await; let _ = fs::remove_file(&part).await; } got
    }
}
pub fn row(e: &Entry) -> V { json!({"name":e.name,"dir":e.dir,"link":e.link,"size":e.size,"mode":e.mode,"uid":e.uid,"time":e.time}) }
