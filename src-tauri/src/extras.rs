//! Small things the window asks the Mac for: the clipboard, saving a terminal's text, and a new SSH key.
use crate::{Core, files, nonce, s};
use anyhow::{Result, anyhow, bail};
use serde_json::{Value as V, json};
use std::process::Stdio;

pub async fn clipboard() -> Result<V> {
    let (cmd, args): (&str, &[&str]) = if cfg!(target_os = "macos") { ("/usr/bin/pbpaste", &[]) } else { ("xclip", &["-o", "-selection", "clipboard"]) };
    let o = tokio::process::Command::new(cmd).args(args).env("LC_CTYPE", "UTF-8").env("LANG", "en_US.UTF-8").stdin(Stdio::null()).output().await;
    Ok(json!(o.ok().filter(|o| o.status.success()).map(|o| String::from_utf8_lossy(&o.stdout).into_owned()).unwrap_or_default()))
}
/// A terminal's text into Downloads, beside an older file of the same name.
pub async fn save_output(core: &Core, a: &V) -> Result<V> {
    let d = core.home.join("Downloads"); tokio::fs::create_dir_all(&d).await?;
    let p = files::free(&d, if s(a, "name").is_empty() { "terminal.log" } else { s(a, "name") });
    let mut o = tokio::fs::OpenOptions::new(); o.write(true).create_new(true);
    #[cfg(unix)] o.mode(0o600);
    let mut f = o.open(&p).await?; tokio::io::AsyncWriteExt::write_all(&mut f, format!("{}\n", s(a, "text")).as_bytes()).await?; tokio::io::AsyncWriteExt::flush(&mut f).await?;
    Ok(json!(format!("Downloads/{}", p.file_name().unwrap_or_default().to_string_lossy())))
}
/// A new key in ~/.ssh, made by ssh-keygen. An existing file is never touched. The passphrase reaches ssh-keygen
/// through the environment of a helper it asks, so it is in no command line and no file.
pub async fn keygen(core: &Core, a: &V) -> Result<V> {
    let (name, kind, phrase) = (s(a, "name"), s(a, "kind"), s(a, "phrase"));
    if name.is_empty() || name.starts_with(['-', '.']) || !name.chars().all(|c| c.is_ascii_alphanumeric() || "-_.".contains(c)) { bail!("Use letters, numbers, dots and dashes in the name") }
    let d = core.home.join(".ssh"); if !d.exists() { std::fs::create_dir_all(&d)?; #[cfg(unix)] { use std::os::unix::fs::PermissionsExt; std::fs::set_permissions(&d, std::fs::Permissions::from_mode(0o700))?; } }
    let file = d.join(name); let public = d.join(format!("{name}.pub"));
    if file.symlink_metadata().is_ok() || public.symlink_metadata().is_ok() { bail!("A file called {name} is already in ~/.ssh. Use another name") }
    let me = std::env::var("USER").unwrap_or_default(); let mac = hostname().await;
    let mut c = tokio::process::Command::new("ssh-keygen"); c.args(["-q", "-C", &format!("{me}@{mac}")]).arg("-f").arg(&file).stdin(Stdio::null()).stdout(Stdio::null()).stderr(Stdio::piped()).kill_on_drop(true);
    if kind == "rsa" { c.args(["-t", "rsa", "-b", "4096"]); } else { c.args(["-t", "ed25519"]); }
    let mut helper = None;
    if phrase.is_empty() { c.args(["-N", ""]); } else {
        let h = core.data.join(format!("askpass-{}", &nonce()[..8]));
        let mut o = std::fs::OpenOptions::new(); o.write(true).create_new(true); #[cfg(unix)] { use std::os::unix::fs::OpenOptionsExt; o.mode(0o700); }
        std::io::Write::write_all(&mut o.open(&h)?, b"#!/bin/sh\nprintf '%s\\n' \"$HATCH_PHRASE\"\n")?;
        c.env("SSH_ASKPASS", &h).env("SSH_ASKPASS_REQUIRE", "force").env("HATCH_PHRASE", phrase).env("DISPLAY", ":0"); helper = Some(h);
    }
    #[cfg(unix)] unsafe { c.pre_exec(|| { libc::setsid(); Ok(()) }); } // no terminal to ask on, so it asks the helper
    let o = tokio::time::timeout(std::time::Duration::from_secs(60), c.output()).await;
    if let Some(h) = helper { let _ = std::fs::remove_file(h); }
    let o = o.map_err(|_| anyhow!("ssh-keygen did not finish"))??;
    if !o.status.success() { bail!("The key was not made: {}", String::from_utf8_lossy(&o.stderr).trim()) }
    let line = std::fs::read_to_string(&public)?;
    Ok(json!({"file":format!("~/.ssh/{name}"),"phrase":!phrase.is_empty(),"public":line.trim()}))
}
async fn hostname() -> String { tokio::process::Command::new("hostname").arg("-s").output().await.ok().map(|o| String::from_utf8_lossy(&o.stdout).trim().to_string()).filter(|h| !h.is_empty()).unwrap_or_else(|| "mac".into()) }
