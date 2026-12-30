//! Small things the window asks the Mac for: the clipboard, saving a terminal's text, and a new SSH key.
use crate::{Core, files, os, s};
#[cfg(unix)]
use crate::nonce;
#[cfg(unix)]
use anyhow::anyhow;
use anyhow::{Result, bail};
use serde_json::{Value as V, json};

pub async fn clipboard() -> Result<V> { Ok(json!(os::clipboard().await)) }
/// A terminal's text into Downloads, beside an older file of the same name.
pub async fn save_output(core: &Core, a: &V) -> Result<V> {
    let d = core.home.join("Downloads"); tokio::fs::create_dir_all(&d).await?;
    let p = files::free(&d, if s(a, "name").is_empty() { "terminal.log" } else { s(a, "name") });
    let mut o = tokio::fs::OpenOptions::new(); o.write(true).create_new(true);
    #[cfg(unix)] o.mode(0o600);
    let mut f = o.open(&p).await?; tokio::io::AsyncWriteExt::write_all(&mut f, format!("{}\n", s(a, "text")).as_bytes()).await?; tokio::io::AsyncWriteExt::flush(&mut f).await?;
    Ok(json!(format!("Downloads/{}", p.file_name().unwrap_or_default().to_string_lossy())))
}
/// A new key in ~/.ssh. An existing file is never touched.
pub async fn keygen(core: &Core, a: &V) -> Result<V> {
    let (name, kind, phrase) = (s(a, "name"), s(a, "kind"), s(a, "phrase"));
    if name.is_empty() || name.starts_with(['-', '.']) || !name.chars().all(|c| c.is_ascii_alphanumeric() || "-_.".contains(c)) { bail!("Use letters, numbers, dots and dashes in the name") }
    if cfg!(windows) && os::windows_name(name) != name { bail!("Windows does not allow that name. Use another one") }
    let d = core.home.join(".ssh"); if !d.exists() { std::fs::create_dir_all(&d)?; #[cfg(unix)] { use std::os::unix::fs::PermissionsExt; std::fs::set_permissions(&d, std::fs::Permissions::from_mode(0o700))?; } }
    let file = d.join(name); let public = d.join(format!("{name}.pub"));
    if file.symlink_metadata().is_ok() || public.symlink_metadata().is_ok() { bail!("A file called {name} is already in ~/.ssh. Use another name") }
    let comment = format!("{}@{}", os::user().unwrap_or_default(), os::hostname().await);
    make(core, &file, &public, kind, phrase, &comment).await?;
    let line = std::fs::read_to_string(&public)?;
    Ok(json!({"file":format!("~/.ssh/{name}"),"phrase":!phrase.is_empty(),"public":line.trim()}))
}
/// Made by ssh-keygen. The passphrase reaches it through the environment of a helper it asks, so it is in no command
/// line and no file.
#[cfg(unix)]
async fn make(core: &Core, file: &std::path::Path, public: &std::path::Path, kind: &str, phrase: &str, comment: &str) -> Result<()> {
    use std::process::Stdio; let _ = public;
    let mut c = tokio::process::Command::new("ssh-keygen"); c.args(["-q", "-C", comment]).arg("-f").arg(file).stdin(Stdio::null()).stdout(Stdio::null()).stderr(Stdio::piped()).kill_on_drop(true);
    if kind == "rsa" { c.args(["-t", "rsa", "-b", "4096"]); } else { c.args(["-t", "ed25519"]); }
    let mut helper = None;
    if phrase.is_empty() { c.args(["-N", ""]); } else {
        let h = core.data.join(format!("askpass-{}", &nonce()[..8]));
        let mut o = std::fs::OpenOptions::new(); o.write(true).create_new(true); { use std::os::unix::fs::OpenOptionsExt; o.mode(0o700); }
        std::io::Write::write_all(&mut o.open(&h)?, b"#!/bin/sh\nprintf '%s\\n' \"$HATCH_PHRASE\"\n")?;
        c.env("SSH_ASKPASS", &h).env("SSH_ASKPASS_REQUIRE", "force").env("HATCH_PHRASE", phrase).env("DISPLAY", ":0"); helper = Some(h);
    }
    unsafe { c.pre_exec(|| { libc::setsid(); Ok(()) }); } // no terminal to ask on, so it asks the helper
    let o = tokio::time::timeout(std::time::Duration::from_secs(60), c.output()).await;
    if let Some(h) = helper { let _ = std::fs::remove_file(h); }
    let o = o.map_err(|_| anyhow!("ssh-keygen did not finish"))??;
    if !o.status.success() { bail!("The key was not made: {}", String::from_utf8_lossy(&o.stderr).trim()) }
    Ok(())
}
/// Windows has no shell script that ssh-keygen could ask for the passphrase, so the key is made here, in the same
/// format. The passphrase never leaves the app.
#[cfg(windows)]
async fn make(_: &Core, file: &std::path::Path, public: &std::path::Path, kind: &str, phrase: &str, comment: &str) -> Result<()> {
    let (file, public) = (file.to_path_buf(), public.to_path_buf()); let (rsa, phrase, comment) = (kind == "rsa", phrase.to_string(), comment.to_string());
    tokio::task::spawn_blocking(move || write_key(&file, &public, rsa, &phrase, &comment)).await?
}
#[cfg(any(windows, test))]
fn write_key(file: &std::path::Path, public: &std::path::Path, rsa: bool, phrase: &str, comment: &str) -> Result<()> {
    use russh::keys::{Algorithm, PrivateKey, key::safe_rng, ssh_key::{LineEnding, private::{KeypairData, RsaKeypair}}};
    use std::io::Write;
    let mut rng = safe_rng();
    let mut key = if rsa { PrivateKey::new(KeypairData::from(RsaKeypair::random(&mut rng, 4096)?), comment)? } else { let mut k = PrivateKey::random(&mut rng, Algorithm::Ed25519)?; k.set_comment(comment); k };
    let line = format!("{}\n", key.public_key().to_openssh()?);
    if !phrase.is_empty() { key = key.encrypt(&mut rng, phrase)?; }
    let new = |p: &std::path::Path, t: &[u8]| -> Result<()> { let mut o = std::fs::OpenOptions::new(); o.write(true).create_new(true); #[cfg(unix)] std::os::unix::fs::OpenOptionsExt::mode(&mut o, 0o600); // tests; Windows goes by the folder
        o.open(p)?.write_all(t)?; Ok(()) };
    new(file, key.to_openssh(LineEnding::LF)?.as_bytes())?; new(public, line.as_bytes())
}

#[cfg(test)]
mod tests {
    use super::*;
    /// The keys Windows makes are the ones OpenSSH reads.
    #[test] fn a_key_made_here_opens_with_openssh() {
        let d = std::env::temp_dir().join(format!("hatch-key-{}", crate::nonce())); std::fs::create_dir_all(&d).unwrap();
        for phrase in ["", "open sesame"] {
            let (file, public) = (d.join(format!("k{}", phrase.len())), d.join(format!("k{}.pub", phrase.len())));
            write_key(&file, &public, false, phrase, "me@pc").unwrap();
            let line = std::fs::read_to_string(&public).unwrap(); assert!(line.starts_with("ssh-ed25519 ") && line.trim().ends_with(" me@pc"), "{line}");
            let o = std::process::Command::new("ssh-keygen").args(["-y", "-P", phrase, "-f"]).arg(&file).output().unwrap();
            assert!(o.status.success(), "{}", String::from_utf8_lossy(&o.stderr));
            assert_eq!(String::from_utf8_lossy(&o.stdout).split_whitespace().nth(1), line.split_whitespace().nth(1));
            if !phrase.is_empty() { assert!(!std::process::Command::new("ssh-keygen").args(["-y", "-P", "wrong", "-f"]).arg(&file).output().unwrap().status.success()); }
            assert!(write_key(&file, &public, false, phrase, "x").is_err(), "an existing file is never touched");
        }
        let _ = std::fs::remove_dir_all(d);
    }
}
