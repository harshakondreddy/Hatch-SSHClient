//! known_hosts check that also honours hashed names, wildcards, negation, @revoked and "known host, other key type".
use hmac::{Hmac, KeyInit, Mac}; use russh::keys::{parse_public_key_base64, Algorithm, PublicKey}; use sha1::Sha1;
#[derive(Debug, PartialEq)] pub enum Verdict { Known, Unknown, OtherType { line: usize }, Changed { line: usize }, Revoked { line: usize } }
fn glob(p: &[u8], s: &[u8]) -> bool { match (p.first(), s.first()) { (None, None) => true, (Some(b'*'), _) => glob(&p[1..], s) || (!s.is_empty() && glob(p, &s[1..])), (Some(b'?'), Some(_)) => glob(&p[1..], &s[1..]), (Some(a), Some(b)) => a.eq_ignore_ascii_case(b) && glob(&p[1..], &s[1..]), _ => false } }
fn hashed(e: &str, name: &str) -> bool { let mut p = e.split('|').skip(2); let d = |x: Option<&str>| x.and_then(|x| data_encoding::BASE64.decode(x.as_bytes()).ok());
  let (Some(salt), Some(h)) = (d(p.next()), d(p.next())) else { return false }; let Ok(m) = <Hmac<Sha1> as KeyInit>::new_from_slice(&salt) else { return false }; m.chain_update(name.as_bytes()).verify_slice(&h).is_ok() }
fn matches(field: &str, name: &str) -> bool { let mut hit = false; for e in field.split(',') { if e.starts_with("|1|") { hit |= hashed(e, name) } else if let Some(n) = e.strip_prefix('!') { if glob(n.as_bytes(), name.as_bytes()) { return false } } else if glob(e.as_bytes(), name.as_bytes()) { hit = true } } hit }
pub fn name(host: &str, port: u16) -> String { if port == 22 { host.to_lowercase() } else { format!("[{}]:{port}", host.to_lowercase()) } }
fn rows<'a>(text: &'a str, n: &'a str) -> impl Iterator<Item = (usize, bool, PublicKey)> + 'a { text.lines().enumerate().filter_map(move |(i, l)| { let mut f = l.split_whitespace().peekable(); if f.peek()?.starts_with('#') { return None }
    let marker = if f.peek()?.starts_with('@') { f.next() } else { None }; if marker == Some("@cert-authority") { return None } let h = f.next()?; f.next()?; let k = parse_public_key_base64(f.next()?).ok()?; matches(h, n).then_some((i + 1, marker == Some("@revoked"), k)) }) }
pub fn check(text: &str, host: &str, port: u16, key: &PublicKey) -> Verdict { let n = name(host, port); let all: Vec<_> = rows(text, &n).collect();
  if let Some(r) = all.iter().find(|r| r.1 && r.2.key_data() == key.key_data()) { return Verdict::Revoked { line: r.0 } } let live: Vec<_> = all.iter().filter(|r| !r.1).collect();
  if live.iter().any(|r| r.2.key_data() == key.key_data()) { return Verdict::Known } if let Some(r) = live.iter().find(|r| r.2.algorithm() == key.algorithm()) { return Verdict::Changed { line: r.0 } }
  live.first().map_or(Verdict::Unknown, |r| Verdict::OtherType { line: r.0 }) }
/// The key saved on one line of known_hosts.
pub fn saved(text: &str, line: usize) -> Option<PublicKey> { let l = text.lines().nth(line.checked_sub(1)?)?; let mut f = l.split_whitespace().skip_while(|x| x.starts_with('@')).skip(2); parse_public_key_base64(f.next()?).ok() }
/// Ask the server for key types already on file first, as OpenSSH does.
pub fn prefer(text: &str, host: &str, port: u16, mut all: Vec<Algorithm>) -> Vec<Algorithm> { let n = name(host, port); let have: Vec<_> = rows(text, &n).filter(|r| !r.1).map(|r| r.2.algorithm()).collect(); let fam = |a: &Algorithm| matches!(a, Algorithm::Rsa { .. }); all.sort_by_key(|a| !have.iter().any(|h| h == a || (fam(h) && fam(a)))); all }
