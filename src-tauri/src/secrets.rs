//! Passwords are never written to a file. With the `keychain` feature they are kept in the Mac's Keychain, and the
//! first use after launch asks for Touch ID or the Mac password. Without it they are kept in memory until quit.
use anyhow::{Result, bail};

#[cfg(all(target_os = "macos", feature = "keychain"))]
mod imp {
    use super::*;
    use std::sync::atomic::{AtomicBool, Ordering::Relaxed};
    const SERVICE: &str = "dev.harsha.sshclient";
    static OPEN: AtomicBool = AtomicBool::new(false);

    fn touch_id() -> bool {
        use block2::RcBlock;
        use objc2::runtime::Bool;
        use objc2_foundation::{NSError, NSString};
        use objc2_local_authentication::{LAContext, LAPolicy};
        let (tx, rx) = std::sync::mpsc::channel();
        unsafe {
            let c = LAContext::new();
            if c.canEvaluatePolicy_error(LAPolicy::DeviceOwnerAuthentication).is_err() { return false }
            let done = RcBlock::new(move |ok: Bool, _: *mut NSError| { let _ = tx.send(ok.as_bool()); });
            c.evaluatePolicy_localizedReason_reply(LAPolicy::DeviceOwnerAuthentication, &NSString::from_str("use your saved server passwords"), &done);
            rx.recv_timeout(std::time::Duration::from_secs(90)).unwrap_or(false)
        }
    }
    pub fn lock() { OPEN.store(false, Relaxed) }
    pub fn held(_: &str) -> bool { true } // Keychain keeps them, and asking it would bring up Touch ID
    pub fn get(k: &str) -> Result<Option<String>> {
        let v = match keyring::Entry::new(SERVICE, k)?.get_password() { Ok(v) => v, Err(keyring::Error::NoEntry) => return Ok(None), Err(e) => bail!("Keychain: {e}") };
        if !OPEN.load(Relaxed) { if !touch_id() { return Ok(None) } OPEN.store(true, Relaxed) }
        Ok(Some(v))
    }
    pub fn set(k: &str, v: &str) -> Result<()> { OPEN.store(true, Relaxed); Ok(keyring::Entry::new(SERVICE, k)?.set_password(v)?) }
    pub fn delete(k: &str) { if let Ok(e) = keyring::Entry::new(SERVICE, k) { let _ = e.delete_credential(); } }
}

// Memory only: the Mac build without the keychain feature, and tests on other systems.
#[cfg(not(all(target_os = "macos", feature = "keychain")))]
mod imp {
    use super::*;
    use std::{collections::HashMap, sync::Mutex};
    static M: Mutex<Option<HashMap<String, String>>> = Mutex::new(None);
    pub fn lock() {}
    pub fn held(k: &str) -> bool { M.lock().unwrap().get_or_insert_default().contains_key(k) }
    pub fn get(k: &str) -> Result<Option<String>> { if k.contains('\0') { bail!("bad key") } Ok(M.lock().unwrap().get_or_insert_default().get(k).cloned()) }
    pub fn set(k: &str, v: &str) -> Result<()> { M.lock().unwrap().get_or_insert_default().insert(k.into(), v.into()); Ok(()) }
    pub fn delete(k: &str) { M.lock().unwrap().get_or_insert_default().remove(k); }
}

pub use imp::{held, lock};
async fn off<T: Send + 'static>(f: impl FnOnce() -> T + Send + 'static) -> Result<T> { Ok(tokio::task::spawn_blocking(f).await?) }
pub async fn get(k: String) -> Option<String> { off(move || imp::get(&k)).await.ok().and_then(|r| r.ok()).flatten() }
pub async fn set(k: String, v: String) -> Result<()> { off(move || imp::set(&k, &v)).await? }
pub async fn delete(k: String) { let _ = off(move || imp::delete(&k)).await; }
