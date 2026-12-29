//! What differs between Windows and the rest. The text rules are built everywhere, so they are tested on every system.
use std::path::PathBuf;

/// This computer, as a message calls it.
pub const HERE: &str = if cfg!(windows) { "this PC" } else { "this Mac" };

/// Who is logged in.
pub fn user() -> Option<String> { std::env::var(if cfg!(windows) { "USERNAME" } else { "USER" }).ok() }

/// Random bytes from the system.
pub fn random(b: &mut [u8]) {
    #[cfg(unix)] { use std::io::Read; std::fs::File::open("/dev/urandom").and_then(|mut f| f.read_exact(b)).expect("random numbers"); }
    #[cfg(windows)] getrandom::fill(b).expect("random numbers");
}

/// A program run in the background must not flash a console window of its own.
pub trait Quiet { fn quiet(&mut self) -> &mut Self; }
#[cfg(windows)] const NO_WINDOW: u32 = 0x0800_0000;
impl Quiet for std::process::Command {
    fn quiet(&mut self) -> &mut Self { #[cfg(windows)] std::os::windows::process::CommandExt::creation_flags(self, NO_WINDOW); self }
}
impl Quiet for tokio::process::Command {
    fn quiet(&mut self) -> &mut Self { #[cfg(windows)] self.creation_flags(NO_WINDOW); self }
}

/// Opens a link or a file with whatever this computer uses for it. No shell reads the text.
pub fn open(target: &std::ffi::OsStr) {
    #[cfg(not(windows))] let mut c = { let mut c = std::process::Command::new("open"); c.arg("--"); c };
    #[cfg(windows)] let mut c = { let mut c = std::process::Command::new("rundll32.exe"); c.arg("url.dll,FileProtocolHandler"); c };
    let _ = c.arg(target).quiet().spawn();
}

// ---- paths. The window splits and joins paths with "/", starting at "/". "C:\Users" is "/C:/Users" there,
// and "/" itself is the list of drives.

/// A Windows path as the window writes it.
pub fn slashed(p: &str) -> String {
    let p = if let Some(r) = p.strip_prefix(r"\\?\UNC\") { format!(r"\\{r}") } else { p.strip_prefix(r"\\?\").unwrap_or(p).to_string() };
    let mut p = p.replace('\\', "/"); if p.len() > 3 && p.ends_with('/') { p.pop(); }
    if drive(&p) { p.insert(0, '/'); if p.len() == 4 && p.ends_with('/') { p.pop(); } }
    p
}
/// The window's writing as a Windows path. A path that is one already stays.
pub fn unslashed(p: &str) -> String {
    let p = match p.strip_prefix('/') { Some(r) if drive(r) => r, _ => p };
    if p.len() == 2 && drive(p) { format!("{p}/") } else { p.to_string() }
}
fn drive(p: &str) -> bool { let b = p.as_bytes(); b.len() >= 2 && b[0].is_ascii_alphabetic() && b[1] == b':' && (b.len() == 2 || b[2] == b'/') }

/// A path on this computer, from the window.
pub fn path(p: &str) -> PathBuf { if cfg!(windows) { unslashed(p).into() } else { p.into() } }
/// A path on this computer, for the window.
pub fn shown(p: &std::path::Path) -> String { let p = p.to_string_lossy(); if cfg!(windows) { slashed(&p) } else { p.into_owned() } }

/// Names a server may use and Windows may not: separators, a few signs, device names, a dot or space at the end.
pub fn windows_name(n: &str) -> String {
    let mut s: String = n.chars().map(|c| if c.is_control() || "<>:\"/\\|?*".contains(c) { '_' } else { c }).collect();
    let kept = s.trim_end_matches(['.', ' ']).len(); if kept < s.len() || s.is_empty() { let gone = s.len() - kept; s.truncate(kept); s.push_str(&"_".repeat(gone.max(1))); }
    let stem = s.split('.').next().unwrap_or("").trim_end().to_ascii_uppercase();
    let device = ["CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$"].contains(&stem.as_str()) || (stem.chars().count() == 4 && (stem.starts_with("COM") || stem.starts_with("LPT")) && stem.ends_with(|c: char| ('1'..='9').contains(&c) || "¹²³".contains(c)));
    if device { s.insert(0, '_') }
    s
}
/// The name a file from elsewhere gets on this computer.
pub fn file_name(n: &str) -> String { if cfg!(windows) { windows_name(n) } else { n.replace(['/', '\0'], "_") } }

/// Keeps the computer from sleeping until dropped, or two hours at most.
#[allow(dead_code)] // held for what dropping it does
pub struct Awake(#[cfg(not(windows))] std::process::Child, #[cfg(windows)] std::sync::mpsc::Sender<()>);
#[cfg(not(windows))]
impl Awake {
    /// "caffeinate" ends by itself with the app, and after two hours whatever happens.
    pub fn start() -> Option<Awake> {
        if !cfg!(target_os = "macos") { return None }
        std::process::Command::new("/usr/bin/caffeinate").args(["-i", "-t", "7200", "-w", &std::process::id().to_string()]).spawn().ok().map(Awake)
    }
}
#[cfg(not(windows))]
impl Drop for Awake { fn drop(&mut self) { let _ = self.0.kill(); let _ = self.0.wait(); } }
#[cfg(windows)]
impl Awake {
    /// The wish to stay awake belongs to a thread, so one is kept for as long as it lasts.
    pub fn start() -> Option<Awake> {
        #[link(name = "kernel32")] unsafe extern "system" { fn SetThreadExecutionState(flags: u32) -> u32; }
        const CONTINUOUS: u32 = 0x8000_0000; const SYSTEM_REQUIRED: u32 = 1;
        let (tx, rx) = std::sync::mpsc::channel::<()>(); let (ok, was) = std::sync::mpsc::channel();
        std::thread::spawn(move || unsafe { let _ = ok.send(SetThreadExecutionState(CONTINUOUS | SYSTEM_REQUIRED) != 0); let _ = rx.recv_timeout(std::time::Duration::from_secs(7200)); SetThreadExecutionState(CONTINUOUS); });
        was.recv().unwrap_or(false).then_some(Awake(tx))
    }
}

/// The text on the clipboard, or nothing.
pub async fn clipboard() -> String {
    #[cfg(windows)] { tokio::task::spawn_blocking(|| clipboard_win::get_clipboard_string().unwrap_or_default()).await.unwrap_or_default() }
    #[cfg(not(windows))] {
        let (cmd, args): (&str, &[&str]) = if cfg!(target_os = "macos") { ("/usr/bin/pbpaste", &[]) } else { ("xclip", &["-o", "-selection", "clipboard"]) };
        let o = tokio::process::Command::new(cmd).args(args).env("LC_CTYPE", "UTF-8").env("LANG", "en_US.UTF-8").stdin(std::process::Stdio::null()).output().await;
        o.ok().filter(|o| o.status.success()).map(|o| String::from_utf8_lossy(&o.stdout).into_owned()).unwrap_or_default()
    }
}

/// This computer's short name, for the comment of a new key.
pub async fn hostname() -> String {
    let name = if cfg!(windows) { std::env::var("COMPUTERNAME").unwrap_or_default().to_lowercase() } else { tokio::process::Command::new("hostname").arg("-s").output().await.ok().map(|o| String::from_utf8_lossy(&o.stdout).trim().to_string()).unwrap_or_default() };
    if !name.is_empty() { name } else if cfg!(windows) { "pc".into() } else { "mac".into() }
}

/// The ssh-agent of Windows' OpenSSH listens on a named pipe. SSH_AUTH_SOCK can name another one.
#[cfg(windows)]
pub fn agent_pipe() -> String { std::env::var("SSH_AUTH_SOCK").ok().filter(|p| p.starts_with(r"\\.\pipe\")).unwrap_or_else(|| r"\\.\pipe\openssh-ssh-agent".into()) }

#[cfg(test)]
mod tests {
    use super::*;
    #[test] fn windows_paths_become_slash_paths_and_back() {
        for (win, shown) in [(r"C:\", "/C:"), (r"C:\Users\me", "/C:/Users/me"), (r"\\?\C:\Users\me\", "/C:/Users/me"), (r"\\?\UNC\box\share\a", "//box/share/a"), (r"\\box\share", "//box/share")] { assert_eq!(slashed(win), shown, "{win}"); }
        for (shown, win) in [("/C:", "C:/"), ("/C:/Users/me", "C:/Users/me"), ("C:/x", "C:/x"), (r"C:\x", r"C:\x"), ("//box/share", "//box/share"), ("/", "/")] { assert_eq!(unslashed(shown), win, "{shown}"); }
    }
    #[test] fn names_windows_cannot_hold_are_changed() {
        for (from, to) in [("a.txt", "a.txt"), (r"..\..\evil", r".._.._evil"), ("log 10:30?.txt", "log 10_30_.txt"), ("con", "_con"), ("NUL.tar.gz", "_NUL.tar.gz"), ("com1", "_com1"), ("com10", "com10"), ("COM¹", "_COM¹"), ("lpt³.log", "_lpt³.log"), ("console", "console"), ("end. ", "end__"), ("..", "__"), ("", "_"), ("tab\there", "tab_here"), (".bashrc", ".bashrc")] { assert_eq!(windows_name(from), to, "{from:?}"); }
    }
    #[test] fn random_and_names() {
        let (mut a, mut b) = ([0u8; 16], [0u8; 16]); random(&mut a); random(&mut b); assert_ne!(a, b);
        assert!(user().is_some_and(|u| !u.is_empty()) || std::env::var("CI").is_err());
    }
}
#[cfg(all(test, windows))]
mod windows_tests {
    use super::*;
    #[tokio::test] async fn the_clipboard_is_read() {
        let text = "copied é 漢\r\nsecond line"; clipboard_win::set_clipboard_string(text).unwrap(); assert_eq!(clipboard().await, text);
    }
    #[test] fn the_pc_stays_awake_while_asked() { let a = Awake::start(); assert!(a.is_some()); drop(a); assert!(Awake::start().is_some()); }
    #[test] fn this_pc_has_a_name_and_an_agent_pipe() {
        assert!(user().is_some()); assert!(agent_pipe().starts_with(r"\\.\pipe\"));
        assert_eq!(shown(&path("/C:/Windows")), "/C:/Windows"); assert!(path("/C:").is_dir()); assert_eq!(file_name("a:b"), "a_b");
    }
}
