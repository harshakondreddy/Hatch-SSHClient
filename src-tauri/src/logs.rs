//! Session logs: what each terminal printed, as plain text, one file per session (mode 0600) in the data folder's
//! "logs". The first line of a file is the session's name. Kept a few days and never more than the size set.
//! Only what the server prints is recorded, so a password typed at a prompt is not in it.
use crate::{Core, lock, nonce};
use anyhow::{Result, bail};
use serde_json::{Value as V, json};
use std::{fs, io::Write, path::PathBuf, sync::Arc, time::{Duration, SystemTime, UNIX_EPOCH}};

const SHOW: u64 = 512 << 10; // how much of a long log the window gets
enum Esc { No, Start, Csi(Vec<u8>), Osc, OscEnd, Skip }
pub struct Log { core: Arc<Core>, id: String, file: fs::File, line: Vec<u8>, at: usize, esc: Esc, alt: bool, written: u64, checked: u64, cap: u64 }

fn dir(core: &Core) -> PathBuf { core.data.join("logs") }
/// The settings: on unless switched off, 2 or 5 days, at most 50 MB.
fn days(core: &Core) -> u64 { core.setting("logDays").parse().ok().filter(|d| [2, 5].contains(d)).unwrap_or(2) }
fn most(core: &Core) -> u64 { core.setting("logMb").parse().ok().filter(|m| *m > 0 && *m <= 50).unwrap_or(50) << 20 }
fn valid(id: &str) -> Result<()> { if id.is_empty() || !id.chars().all(|c| c.is_ascii_alphanumeric() || c == '-') { bail!("No such log") } Ok(()) }

// The line is kept as bytes; the cursor moves by whole letters.
fn tail(b: u8) -> bool { b & 0xC0 == 0x80 }
fn back(line: &[u8], mut at: usize) -> usize { while at > 0 { at -= 1; if !line.get(at).is_some_and(|b| tail(*b)) { break } } at }
fn ahead(line: &[u8], mut at: usize) -> usize { if at < line.len() { at += 1; while line.get(at).is_some_and(|b| tail(*b)) { at += 1 } } at }

impl Log {
    /// None when recording is off or the file cannot be made: a session never fails because of its log.
    pub fn start(core: &Arc<Core>, name: &str) -> Option<Log> {
        if core.setting("logs") == "false" { return None }
        let d = dir(core); fs::create_dir_all(&d).ok()?; #[cfg(unix)] { use std::os::unix::fs::PermissionsExt; let _ = fs::set_permissions(&d, fs::Permissions::from_mode(0o700)); }
        let id = format!("{}-{}", SystemTime::now().duration_since(UNIX_EPOCH).map(|t| t.as_secs()).unwrap_or(0), &nonce()[..8]);
        let mut o = fs::OpenOptions::new(); o.write(true).create_new(true); #[cfg(unix)] { use std::os::unix::fs::OpenOptionsExt; o.mode(0o600); }
        let mut file = o.open(d.join(format!("{id}.log"))).ok()?; writeln!(file, "{}", name.replace(['\n', '\r'], " ")).ok()?;
        lock(&core.logging).insert(id.clone()); prune(core);
        Some(Log { core: core.clone(), id, file, line: vec![], at: 0, esc: Esc::No, alt: false, written: 0, checked: 0, cap: most(core) / 5 })
    }
    /// Takes terminal output and keeps the text of it: colors and cursor moves go, edits to a line are applied, and
    /// full-screen programs (Vim, top) are left out.
    pub fn add(&mut self, data: &[u8]) {
        for &c in data {
            match &mut self.esc {
                Esc::No => match c {
                    0x1b => self.esc = Esc::Start,
                    b'\n' => self.end_line(),
                    b'\r' => self.at = 0,
                    8 => self.at = back(&self.line, self.at),
                    c if c >= 32 && c != 127 || c == b'\t' => if !self.alt { if self.at >= self.line.len() { self.line.push(c) } else if tail(c) { self.line.insert(self.at, c) } else { self.line[self.at] = c; while self.line.get(self.at + 1).is_some_and(|b| tail(*b)) { self.line.remove(self.at + 1); } } self.at += 1; if self.line.len() > 16 << 10 { self.end_line() } }
                    _ => {}
                },
                Esc::Start => self.esc = match c { b'[' => Esc::Csi(vec![]), b']' | b'P' | b'_' | b'^' => Esc::Osc, b'(' | b')' | b'#' => Esc::Skip, _ => Esc::No },
                Esc::Skip => self.esc = Esc::No,
                Esc::Osc => if c == 7 { self.esc = Esc::No } else if c == 0x1b { self.esc = Esc::OscEnd },
                Esc::OscEnd => self.esc = if c == b'\\' { Esc::No } else { Esc::Osc },
                Esc::Csi(p) => if (0x40..=0x7e).contains(&c) {
                    let p = std::mem::take(p); self.esc = Esc::No; let n = std::str::from_utf8(&p).ok().and_then(|p| p.split(';').next()?.parse::<usize>().ok()).unwrap_or(0);
                    match c {
                        b'h' | b'l' if matches!(p.as_slice(), b"?1049" | b"?1047" | b"?47") => self.alt = c == b'h',
                        b'K' => if n == 0 { self.line.truncate(self.at) } else if n == 2 { self.line.clear() },
                        b'C' => for _ in 0..n.max(1).min(self.line.len()) { self.at = ahead(&self.line, self.at) },
                        b'D' => for _ in 0..n.max(1).min(self.line.len()) { self.at = back(&self.line, self.at) },
                        b'P' => { let mut e = self.at; for _ in 0..n.max(1).min(self.line.len()) { e = ahead(&self.line, e) } if self.at < e { self.line.drain(self.at..e); } }
                        b'@' => { if self.at <= self.line.len() { for _ in 0..n.clamp(1, 512).min((16usize << 10).saturating_sub(self.line.len())) { self.line.insert(self.at, b' ') } } }
                        _ => {}
                    }
                } else if p.len() < 64 { p.push(c) },
            }
        }
    }
    fn end_line(&mut self) {
        self.at = 0; if self.alt || self.written >= self.cap { self.line.clear(); return }
        let mut t = String::from_utf8_lossy(&self.line).trim_end().to_string(); self.line.clear(); t.push('\n');
        if self.file.write_all(t.as_bytes()).is_err() { return } self.written += t.len() as u64;
        if self.written >= self.cap { let _ = self.file.write_all(b"[The log of this session is full]\n"); }
        // Keep the total in bounds while it is being written. When the others are all open, this one stops.
        if self.written - self.checked > 256 << 10 { self.checked = self.written; if prune(&self.core) > most(&self.core) { self.cap = self.written } }
    }
}
impl Drop for Log { fn drop(&mut self) { if !self.line.is_empty() { self.end_line() } lock(&self.core.logging).remove(&self.id); prune(&self.core); } }

/// (id, size, when last written), oldest first. Each file is asked itself: the folder listing on Windows keeps the old
/// size of one still being written.
fn files(core: &Core) -> Vec<(String, u64, SystemTime)> {
    let mut v: Vec<_> = fs::read_dir(dir(core)).into_iter().flatten().flatten().filter_map(|e| { let id = e.file_name().to_str()?.strip_suffix(".log")?.to_string(); let m = fs::metadata(e.path()).ok()?; Some((id, m.len(), m.modified().ok()?)) }).collect();
    v.sort_by_key(|x| x.2); v
}
/// Removes logs that are too old, then the oldest until the rest fit. A log still being written stays.
pub fn prune(core: &Core) -> u64 {
    let open = lock(&core.logging).clone(); let old = SystemTime::now() - Duration::from_secs(days(core) * 86400); let most = most(core);
    let v = files(core); let mut total: u64 = v.iter().map(|x| x.1).sum();
    for (id, size, when) in v { if !open.contains(&id) && (when < old || total > most) && fs::remove_file(dir(core).join(format!("{id}.log"))).is_ok() { total -= size } }
    total
}
pub fn list(core: &Core) -> V {
    prune(core); let open = lock(&core.logging).clone();
    V::Array(files(core).into_iter().rev().map(|(id, size, _)| {
        let mut first = String::new(); if let Ok(f) = fs::File::open(dir(core).join(format!("{id}.log"))) { let _ = std::io::BufRead::read_line(&mut std::io::BufReader::new(f), &mut first); }
        let time: u64 = id.split('-').next().and_then(|t| t.parse().ok()).unwrap_or(0);
        json!({"id":id,"name":first.trim_end(),"time":time,"size":size.saturating_sub(first.len() as u64),"open":open.contains(&id)})
    }).collect())
}
/// The lines that hold the words, newest session first, at most 200.
pub fn find(core: &Core, q: &str) -> Result<V> {
    let q = q.to_lowercase(); let mut hits = vec![]; let mut more = false;
    if !q.trim().is_empty() {
        'all: for l in list(core).as_array().into_iter().flatten() {
            let id = l["id"].as_str().unwrap_or(""); let Ok(b) = fs::read(dir(core).join(format!("{id}.log"))) else { continue };
            for line in String::from_utf8_lossy(&b).lines().skip(1).filter(|x| x.to_lowercase().contains(&q)) {
                if hits.len() == 200 { more = true; break 'all }
                hits.push(json!({"id":id,"name":l["name"],"time":l["time"],"line":line.chars().take(2000).collect::<String>()}));
            }
        }
    }
    Ok(json!({"hits":hits,"more":more}))
}
pub fn read(core: &Core, id: &str) -> Result<V> {
    use std::io::{Read, Seek, SeekFrom}; valid(id)?; let mut f = fs::File::open(dir(core).join(format!("{id}.log")))?; let len = f.metadata()?.len();
    let cut = len > SHOW; if cut { f.seek(SeekFrom::Start(len - SHOW))?; } let mut b = vec![]; f.read_to_end(&mut b)?; let t = String::from_utf8_lossy(&b);
    let t = t.split_once('\n').map(|x| x.1).unwrap_or(""); Ok(json!(if cut { format!("[Only the end of this log is shown]\n{t}") } else { t.to_string() }))
}
pub fn drop_logs(core: &Core, id: &str) -> Result<V> {
    let open = lock(&core.logging).clone();
    if id.is_empty() { for (id, ..) in files(core) { if !open.contains(&id) { let _ = fs::remove_file(dir(core).join(format!("{id}.log"))); } } }
    else { valid(id)?; if open.contains(id) { bail!("This log is still recording. Close its terminal first") } fs::remove_file(dir(core).join(format!("{id}.log")))?; }
    Ok(V::Null)
}

#[cfg(test)]
mod tests {
    #[test] fn keeps_the_text_only() {
        let d = std::env::temp_dir().join(crate::nonce());
        let core = crate::Core::new(d.clone(), d.clone(), std::sync::Arc::new(|_, _| {})).unwrap();
        let mut l = super::Log::start(&core, "box").unwrap();
        l.add(b"\x1b]7;file://0@h/root\x07\x1b[31mroot\x1b[0m# lx\x08\x1b[Ks\r\n"); l.add(b"10%\r100% done\n\x1b[?1049hvim screen\n\x1b[?1049lbye");
        drop(l);
        let id = super::list(&core)[0]["id"].as_str().unwrap().to_string();
        assert_eq!(super::read(&core, &id).unwrap(), "root# ls\n100% done\nbye\n");
        assert!(super::read(&core, "../x").is_err());
        let _ = std::fs::remove_dir_all(d);
    }
}
#[cfg(test)]
#[path = "unit/logs.rs"]
mod unit;
