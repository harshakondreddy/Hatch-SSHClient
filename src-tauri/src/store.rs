//! Everything, saved passwords included, is one spreadsheet (mode 0600): ~/Library/Application Support/SSHClient/hosts.xlsx.
//! Edits made in Excel or Numbers are merged with edits made in the app.
use crate::merge::{self, Row, Rows};
use anyhow::{Context, Result};
use calamine::{Data, Reader, Xlsx, open_workbook};
use rust_xlsxwriter::{Format, Workbook};
use serde_json::{Map, Value as V};
use std::{collections::BTreeMap, fs, path::{Path, PathBuf}, time::SystemTime};

pub const SHEETS: [(&str, &[&str]); 8] = [
    ("Hosts", &["id", "name", "group", "address", "port", "user", "key", "root", "jump", "after", "notes", "proxy", "login", "password", "env", "forward", "proto", "files", "os"]),
    ("Groups", &["id", "name", "login", "jump", "after", "env", "root", "forward", "prod"]),
    ("Clusters", &["id", "name", "source", "host", "context", "config"]),
    ("Logins", &["id", "name", "user", "kind", "file", "pw", "phrase", "password"]),
    ("Snippets", &["id", "name", "command"]),
    ("Words", &["id", "text", "color", "style", "capitals", "whole", "on"]),
    ("Tunnels", &["id", "name", "host", "kind", "local", "target", "on"]),
    ("Settings", &["id", "value"]),
];
#[derive(Clone, Default, Debug, PartialEq)]
pub struct Sheet { pub head: Vec<String>, pub rows: Rows, pub order: Vec<String> }
pub type Book = BTreeMap<String, Sheet>;
pub struct Store { pub path: PathBuf, book: Book, seen: Option<SystemTime>, pub note: Option<String> }

fn text(d: &Data) -> String { match d { Data::Empty => String::new(), Data::Float(f) if f.fract() == 0.0 => format!("{}", *f as i64), Data::Bool(b) => if *b { "yes".into() } else { String::new() }, o => o.to_string() } }
pub fn new_id() -> String { crate::nonce()[..10].into() }

fn load(p: &Path) -> Result<Book> {
    let mut w: Xlsx<_> = open_workbook(p).context("hosts.xlsx is not a readable spreadsheet")?;
    let mut book = Book::new();
    for n in w.sheet_names().to_vec() {
        let r = w.worksheet_range(&n)?;
        let mut it = r.rows().map(|r| r.iter().map(text).collect::<Vec<_>>());
        let mut s = Sheet { head: it.next().unwrap_or_default(), ..Default::default() };
        // Two columns with one heading are both kept: the second becomes "name 2".
        let mut twins = vec![];
        for i in 1..s.head.len() { let h = s.head[i].clone(); if !h.is_empty() && s.head[..i].contains(&h) { s.head[i] = (2..).map(|k| format!("{h} {k}")).find(|x| !s.head.contains(x)).unwrap(); twins.push((h, s.head[i].clone())) } }
        let all: Vec<Vec<String>> = it.filter(|r| r.iter().any(|c| !c.is_empty())).collect();
        // A column typed by hand without a heading gets one, so a save does not drop it.
        for i in 0..all.iter().map(Vec::len).max().unwrap_or(0) { if s.head.get(i).is_none_or(|h| h.is_empty()) && all.iter().any(|r| r.get(i).is_some_and(|c| !c.is_empty())) { while s.head.len() <= i { s.head.push(String::new()) } s.head[i] = format!("column {}", i + 1) } }
        for cells in all {
            let mut row: Row = s.head.iter().cloned().zip(cells).filter(|(h, v)| !h.is_empty() && !v.is_empty()).collect();
            // Filled in only under the second heading: it is the value.
            for (h, two) in &twins { if !row.contains_key(h) && let Some(v) = row.remove(two) { row.insert(h.clone(), v); } }
            // A row typed by hand has no id yet. Two rows with the same id come from copy and paste.
            let id = row.get("id").filter(|i| !i.is_empty() && !s.rows.contains_key(*i)).cloned().unwrap_or_else(|| {
                // Made from the row itself, so it is the same at every read until it is saved.
                use std::hash::{Hash, Hasher}; let mut h = std::hash::DefaultHasher::new(); (&n, &row).hash(&mut h); let id = format!("h{:09x}", h.finish() >> 28);
                if s.rows.contains_key(&id) { new_id() } else { id } });
            row.insert("id".into(), id.clone()); s.order.push(id.clone()); s.rows.insert(id, row);
        }
        // "hosts" typed by hand is still the Hosts sheet.
        let n = SHEETS.iter().find(|x| x.0.eq_ignore_ascii_case(&n)).map_or(n, |x| x.0.to_string()); book.insert(n, s);
    }
    Ok(book)
}
/// A full disk must not leave a half-written copy behind.
fn save(p: &Path, book: &Book) -> Result<()> { write(p, book).inspect_err(|_| { let _ = fs::remove_file(p.with_extension("tmp.xlsx")); }) }
fn write(p: &Path, book: &Book) -> Result<()> {
    let tmp = p.with_extension("tmp.xlsx"); let mut w = Workbook::new(); let (bold, plain) = (Format::new().set_bold(), Format::new().set_num_format("@"));
    let known = SHEETS.iter().map(|s| s.0.to_string()); let more: Vec<_> = book.keys().filter(|k| !SHEETS.iter().any(|s| s.0 == *k)).cloned().collect();
    for n in known.chain(more) {
        let Some(s) = book.get(&n) else { continue }; let ws = w.add_worksheet().set_name(&n)?;
        for c in 0..s.head.len().max(16) { ws.set_column_format(c as u16, &plain)?; ws.set_column_width(c as u16, 16)?; }
        for (c, h) in s.head.iter().enumerate() { ws.write_string_with_format(0, c as u16, h, &bold)?; }
        for (r, id) in s.order.iter().filter(|i| s.rows.contains_key(*i)).enumerate() { for (c, h) in s.head.iter().enumerate() { if let Some(v) = s.rows[id].get(h).filter(|v| !v.is_empty()) { ws.write_string_with_format(r as u32 + 1, c as u16, v, &plain)?; } } }
        ws.set_freeze_panes(1, 0)?;
    }
    w.save(&tmp)?; load(&tmp)?; fs::OpenOptions::new().write(true).open(&tmp)?.sync_all()?; // Windows syncs only a file opened for writing
    #[cfg(unix)] { use std::os::unix::fs::PermissionsExt; fs::set_permissions(&tmp, fs::Permissions::from_mode(0o600))?; }
    if p.exists() { fs::copy(p, p.with_extension("backup.xlsx"))?; }
    fs::rename(tmp, p).map_err(|e| if cfg!(windows) && matches!(e.raw_os_error(), Some(5 | 32 | 33)) { anyhow::Error::new(e).context("hosts.xlsx is open in another program, such as Excel. Close it there, then try again") } else { e.into() })
}
fn stamp(p: &Path) -> Option<SystemTime> { fs::metadata(p).ok()?.modified().ok() }

impl Store {
    pub fn open(path: PathBuf) -> Result<Store> {
        if let Some(d) = path.parent() { fs::create_dir_all(d)?; }
        let mut s = Store { path, book: Book::new(), seen: None, note: None };
        if let Err(e) = s.refresh() { // a damaged file is kept; we go back to the backup, or start empty
            let (b, bad) = (s.path.with_extension("backup.xlsx"), s.path.with_extension("damaged.xlsx")); if !s.path.exists() { return Err(e) }
            fs::rename(&s.path, &bad)?;
            let back = b.exists() && fs::copy(&b, &s.path).is_ok() && s.refresh().is_ok();
            if !back { let _ = fs::remove_file(&s.path); s.seen = None; s.refresh()?; }
            s.note = Some(if back { "hosts.xlsx could not be read, so the last good copy was brought back. The other one is kept as hosts.damaged.xlsx" } else { "hosts.xlsx could not be read, so the list is empty. The file is kept as hosts.damaged.xlsx" }.into());
        }
        Ok(s)
    }
    /// Reads the file again when someone else changed it. True when something is new.
    pub fn refresh(&mut self) -> Result<bool> {
        let now = stamp(&self.path); if now.is_some() && now == self.seen { return Ok(false) }
        // Moved away or deleted while the app is open: keep what we have, and the next save writes it back.
        if !self.path.exists() && !self.book.is_empty() { self.seen = None; return Ok(false) }
        #[cfg(unix)] { use std::os::unix::fs::PermissionsExt; if self.path.exists() { let _ = fs::set_permissions(&self.path, fs::Permissions::from_mode(0o600)); } }
        let mut b = if self.path.exists() { load(&self.path)? } else { Book::new() };
        for (n, cols) in SHEETS { let s = b.entry(n.into()).or_default(); for c in cols { if !s.head.iter().any(|h| h == c) { s.head.push(c.to_string()) } } }
        let new = b != self.book; self.book = b; self.seen = now; Ok(new)
    }
    pub fn rows(&self, n: &str) -> Vec<Row> { self.book.get(n).map(|s| s.order.iter().filter_map(|i| s.rows.get(i).cloned()).collect()).unwrap_or_default() }
    pub fn json(&self) -> V { V::Object(SHEETS.iter().map(|(n, _)| (n.to_string(), V::Array(self.rows(n).into_iter().map(|r| V::Object(r.into_iter().map(|(k, v)| (k, V::String(v))).collect::<Map<_, _>>())).collect()))).collect()) }
    /// Saves one server's password without the window knowing. What the window last saw stays the base of its next
    /// save: a row added to the file meanwhile would otherwise look like one the window had deleted.
    pub fn keep_password(&mut self, host: &str, password: &str) -> Result<()> {
        let mut known = self.book.clone(); let mut rows = self.rows("Hosts"); let Some(r) = rows.iter_mut().find(|r| r.get("id").is_some_and(|i| i == host)) else { return Ok(()) };
        r.insert("password".into(), password.into()); let rows: Vec<V> = rows.into_iter().map(|r| V::Object(r.into_iter().map(|(k, v)| (k, V::String(v))).collect())).collect(); self.put("Hosts", &rows)?;
        if let Some(r) = known.get_mut("Hosts").and_then(|s| s.rows.get_mut(host)) { if password.is_empty() { r.remove("password"); } else { r.insert("password".into(), password.into()); } }
        self.book = known; self.seen = None; Ok(())
    }
    /// Replaces one sheet with what the app shows, keeping edits made in the file meanwhile.
    pub fn put(&mut self, n: &str, rows: &[V]) -> Result<()> {
        let base = self.book.get(n).cloned().unwrap_or_default(); let mut mine = Rows::new(); let mut order = vec![];
        for r in rows { let mut row: Row = r.as_object().context("bad row")?.iter().map(|(k, v)| (k.clone(), match v { V::String(s) => s.clone(), V::Bool(true) => "yes".into(), V::Bool(false) | V::Null => String::new(), o => o.to_string() })).collect();
            let id = row.get("id").filter(|i| !i.is_empty()).cloned().unwrap_or_else(new_id); row.insert("id".into(), id.clone());
            if let Some(old) = base.rows.get(&id) { for (k, v) in old { row.entry(k.clone()).or_insert_with(|| v.clone()); } }
            if n == "Hosts" { row.remove("pw"); // only says to the window that a password is saved
                // A duplicated server: the window never holds the password, so it is copied here. "password": "" means the copy logs in another way.
                if let Some(from) = row.remove("from") && !row.contains_key("password") && let Some(p) = base.rows.get(&from).and_then(|r| r.get("password")) { row.insert("password".into(), p.clone()); } }
            row.retain(|_, v| !v.is_empty()); order.push(id.clone()); mine.insert(id, row); }
        if mine.values().any(|r| r.values().any(|v| v.chars().count() > 32_000)) { anyhow::bail!("That text is too long to keep in the spreadsheet (32,000 characters at most)") }
        self.refresh()?; let before = self.book.clone(); let s = self.book.get_mut(n).context("unknown sheet")?;
        let (mut all, _) = merge::merge(&base.rows, &mine, &s.rows);
        for i in &s.order { if !order.contains(i) { order.push(i.clone()) } }
        for i in all.keys() { if !order.contains(i) { order.push(i.clone()) } }
        for r in all.values_mut() { r.retain(|_, v| !v.is_empty()); }
        order.retain(|i| all.contains_key(i)); s.rows = all; s.order = order;
        if let Err(e) = save(&self.path, &self.book) { self.book = before; return Err(e) }
        self.seen = stamp(&self.path); Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::*; use serde_json::json;
    #[test] fn merges_hand_edits_and_recovers() {
        let d = std::env::temp_dir().join(new_id()); let p = d.join("hosts.xlsx"); let mut s = Store::open(p.clone()).unwrap();
        s.put("Hosts", &[json!({"id":"a","name":"lab","port":"02222","root":true}), json!({"id":"b","name":"=1+1"})]).unwrap();
        let mut o = Store::open(p.clone()).unwrap(); assert_eq!(o.rows("Hosts")[0]["port"], "02222"); assert_eq!(o.rows("Hosts")[1]["name"], "=1+1");
        std::thread::sleep(std::time::Duration::from_millis(20));
        o.put("Hosts", &[json!({"id":"a","name":"lab","notes":"by hand"}), json!({"id":"b"}), json!({"name":"third"})]).unwrap();
        s.put("Hosts", &[json!({"id":"a","name":"renamed"})]).unwrap();
        let r = s.rows("Hosts"); assert_eq!((r[0]["name"].as_str(), r[0]["notes"].as_str()), ("renamed", "by hand")); assert_eq!(r.len(), 2); assert_eq!(r[1]["name"], "third");
        fs::write(&p, b"broken").unwrap(); assert!(Store::open(p).unwrap().rows("Hosts").len() >= 2);
    }
    #[test] fn saving_a_password_does_not_delete_a_row_added_by_hand() {
        let d = std::env::temp_dir().join(new_id()); let p = d.join("hosts.xlsx"); let mut app = Store::open(p.clone()).unwrap();
        app.put("Hosts", &[json!({"id":"a","name":"lab"})]).unwrap();
        std::thread::sleep(std::time::Duration::from_millis(20));
        Store::open(p.clone()).unwrap().put("Hosts", &[json!({"id":"a","name":"lab"}), json!({"id":"x","name":"by hand"})]).unwrap();
        app.keep_password("a", "secret").unwrap();
        app.put("Hosts", &[json!({"id":"a","name":"lab","os":"ubuntu"})]).unwrap();   // the window has not seen the new row
        let r = app.rows("Hosts"); assert_eq!(r.iter().map(|r| r["name"].as_str()).collect::<Vec<_>>(), ["lab", "by hand"]); assert_eq!((r[0]["password"].as_str(), r[0]["os"].as_str()), ("secret", "ubuntu"));
    }
}
#[cfg(test)]
#[path = "unit/store.rs"]
mod unit;
