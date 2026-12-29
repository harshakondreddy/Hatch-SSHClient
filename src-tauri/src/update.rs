//! Updates from the releases on GitHub, only when asked. Nothing is installed unless the download matches the
//! checksum GitHub gives for it and holds a whole, newer Hatch. macOS's own curl, hdiutil and codesign do the work.
use crate::{Core, os::Quiet};
use anyhow::{Context, Result, bail};
use serde_json::{Value as V, json};
use std::{path::{Path, PathBuf}, process::Stdio};
use tokio::process::Command;

const REPO: &str = "harshakondreddy/Hatch-SSHClient";
const ID: &str = "dev.harsha.sshclient";

async fn out(program: &str, args: &[&str]) -> Result<String> {
    let o = Command::new(program).args(args).stdin(Stdio::null()).quiet().output().await.with_context(|| format!("{program} did not start"))?;
    if !o.status.success() { bail!("{}", String::from_utf8_lossy(&o.stderr).trim().to_string()) }
    Ok(String::from_utf8_lossy(&o.stdout).into_owned())
}
async fn latest() -> Result<V> {
    let url = format!("https://api.github.com/repos/{REPO}/releases/latest");
    let text = out("curl", &["--proto", "=https", "-fsSL", "--max-time", "20", "-H", "User-Agent: Hatch", &url]).await.context("Could not ask GitHub. Check the internet connection and try again")?;
    serde_json::from_str(&text).context("GitHub gave an answer Hatch cannot read")
}
fn number(release: &V) -> &str { release["tag_name"].as_str().unwrap_or("").trim_start_matches('v') }
fn newer(a: &str, b: &str) -> bool { let n = |v: &str| v.split('.').map(|x| x.parse().unwrap_or(0)).collect::<Vec<u32>>(); n(a) > n(b) }
/// The list under "## Changes" in the release text.
fn notes(body: &str) -> Vec<&str> { body.split("## Changes").nth(1).unwrap_or("").lines().filter_map(|l| l.trim().strip_prefix("- ")).collect() }

pub async fn check() -> Result<V> { let r = latest().await?; Ok(json!({"latest":number(&r),"notes":notes(r["body"].as_str().unwrap_or(""))})) }

/// The Hatch.app this is running from.
fn app() -> Result<PathBuf> {
    let exe = std::env::current_exe()?;
    let app = exe.ancestors().find(|p| p.extension().is_some_and(|x| x == "app")).context("Only the installed app can update itself")?;
    if app.starts_with("/Volumes") || app.to_string_lossy().contains("/AppTranslocation/") { bail!("Move Hatch to Applications first, then update") }
    Ok(app.into())
}
/// Downloads the newest release, checks it and puts it in this app's place. Hatch then opens it once this one has quit.
pub async fn install(core: &Core) -> Result<V> {
    if cfg!(windows) { bail!("Hatch cannot update itself on Windows yet. Download the new installer") }
    let app = app()?; let r = latest().await?; let v = number(&r).to_string();
    if !newer(&v, env!("CARGO_PKG_VERSION")) { bail!("This is already the newest version") }
    let asset = r["assets"].as_array().into_iter().flatten().find(|a| a["name"].as_str().is_some_and(|n| n.ends_with(".dmg"))).context("That release has no download yet")?;
    let url = asset["browser_download_url"].as_str().unwrap_or("");
    if !url.starts_with(&format!("https://github.com/{REPO}/releases/download/")) { bail!("That release points somewhere unexpected, so nothing was downloaded") }
    let want = asset["digest"].as_str().and_then(|d| d.strip_prefix("sha256:")).context("GitHub gives no checksum for this download, so it was not installed")?;
    let dir = core.data.join("update"); let _ = std::fs::remove_dir_all(&dir); std::fs::create_dir_all(&dir)?;
    let done = put(&app, &dir, url, want, &v).await; let _ = std::fs::remove_dir_all(&dir); done?;
    // Waits for this one to be gone, then opens the new one.
    std::process::Command::new("sh").args(["-c", "while kill -0 \"$1\" 2>/dev/null; do sleep 0.2; done; open \"$2\"", "sh", &std::process::id().to_string()]).arg(&app).stdin(Stdio::null()).stdout(Stdio::null()).stderr(Stdio::null()).spawn()?;
    Ok(json!(v))
}
async fn put(app: &Path, dir: &Path, url: &str, want: &str, version: &str) -> Result<()> {
    let text = |p: &Path| p.to_string_lossy().into_owned();
    let (dmg, disk) = (text(&dir.join("Hatch.dmg")), dir.join("disk"));
    out("curl", &["--proto", "=https", "-fsSL", "--max-time", "600", "-o", &dmg, url]).await.context("The download did not finish. Try again")?;
    if out("shasum", &["-a", "256", &dmg]).await?.split_whitespace().next() != Some(want) { bail!("The download does not match its checksum, so it was not installed") }
    let new = app.with_extension("new.app"); let _ = std::fs::remove_dir_all(&new);
    out("hdiutil", &["attach", "-nobrowse", "-readonly", "-mountpoint", &text(&disk), &dmg]).await?;
    let copied = out("ditto", &[&text(&disk.join("Hatch.app")), &text(&new)]).await;
    let _ = out("hdiutil", &["detach", &text(&disk)]).await;
    let ready = async {
        copied.context("Hatch cannot write to the folder it is in")?;
        out("codesign", &["--verify", "--strict", &text(&new)]).await.context("The new app is damaged, so it was not installed")?;
        let plist = text(&new.join("Contents/Info.plist"));
        for (key, is) in [("CFBundleIdentifier", ID), ("CFBundleShortVersionString", version)] { if out("plutil", &["-extract", key, "raw", &plist]).await?.trim() != is { bail!("That download is not Hatch {version}, so it was not installed") } }
        Ok(())
    }.await;
    if let Err(e) = ready { let _ = std::fs::remove_dir_all(&new); return Err(e) }
    // The old one goes to the Trash, so there is a way back.
    let home = std::env::var("HOME").unwrap_or_default();
    let old = Path::new(&home).join(".Trash").join(format!("Hatch {} {}.app", env!("CARGO_PKG_VERSION"), crate::nonce()));
    if let Err(e) = std::fs::rename(app, &old) { let _ = std::fs::remove_dir_all(&new); return Err(e).context("Hatch could not move the old app aside") }
    if let Err(e) = std::fs::rename(&new, app) { let _ = std::fs::rename(&old, app); return Err(e.into()) }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test] fn compares_versions_and_reads_notes() {
        assert!(newer("0.4.10", "0.4.9") && newer("1.0.0", "0.9.9") && !newer("0.4.2", "0.4.2") && !newer("0.4.1", "0.4.2"));
        assert_eq!(notes("## Install\n- no\n\n## Changes\n\nAdded:\n- one\n- two\n"), ["one", "two"]);
    }
}
#[cfg(test)]
#[path = "unit/update.rs"]
mod unit;
