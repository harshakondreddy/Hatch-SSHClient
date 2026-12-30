//! A terminal on this computer, through the same calls the window makes: PowerShell on Windows, your shell elsewhere.
use core_lib::Core;
use serde_json::{Value as V, json};
use std::{sync::{Arc, Mutex}, time::{Duration, Instant}};

#[tokio::test(flavor = "multi_thread")]
async fn a_local_terminal_runs_follows_the_folder_and_ends() {
    let d = std::env::temp_dir().join(format!("hatch-local-{}", std::process::id())); let folder = d.join("a folder é"); std::fs::create_dir_all(&folder).unwrap();
    let (out, events): (Arc<Mutex<Vec<u8>>>, Arc<Mutex<Vec<V>>>) = Default::default();
    let (o, e) = (out.clone(), events.clone());
    let core = Core::new(d.clone(), d.join("data"), Arc::new(move |id, b| if id == 0 { e.lock().unwrap().push(serde_json::from_slice(b).unwrap()) } else { o.lock().unwrap().extend_from_slice(b) })).unwrap();
    core.call("open", json!({"id":1,"host":"local","cols":100,"rows":30})).await.unwrap();
    let text = || String::from_utf8_lossy(&out.lock().unwrap()).into_owned();
    // A Windows console first asks where the cursor is, and waits for the answer, as xterm gives it.
    let mut answered = false;
    let mut until = async |what: &str, done: &mut dyn FnMut() -> bool| { let end = Instant::now() + Duration::from_secs(60); while !done() { if !answered && text().contains("\x1b[6n") { core.fast("input", &json!({"id":1,"d":"\x1b[1;1R"})); answered = true } assert!(Instant::now() < end, "{what}: {:?}", text()); tokio::time::sleep(Duration::from_millis(100)).await } };
    until("a first prompt", &mut || text().len() > 2).await;
    tokio::time::sleep(Duration::from_secs(1)).await;
    let type_in = |line: String| core.fast("input", &json!({"id":1,"d":format!("{line}\r")}));
    type_in(if cfg!(windows) { "echo \"sum=$(40+2)\"".into() } else { "echo sum=$((40+2))".into() });
    until("the command's answer", &mut || text().contains("sum=42")).await;
    type_in(format!("cd '{}'", folder.display()));
    let end = Instant::now() + Duration::from_secs(30);
    loop {
        let at = core.call("cwd", json!({"id":1})).await.unwrap(); let at = at.as_str().unwrap_or("");
        if at.ends_with("/a folder é") { assert!(!at.contains('\\') && at.starts_with('/'), "{at}"); break }
        assert!(Instant::now() < end, "the folder is not followed: {at:?} {:?}", text()); tokio::time::sleep(Duration::from_millis(200)).await;
    }
    type_in("exit 3".into());
    until("the end of the shell", &mut || events.lock().unwrap().iter().any(|e| e["ev"] == "ended" && e["id"] == 1)).await;
    let ended = events.lock().unwrap().iter().find(|e| e["ev"] == "ended").cloned().unwrap(); assert_eq!(ended["code"], 3);
    assert_eq!(core.live(), 0);
    let logs = core.call("logs", json!({})).await.unwrap(); assert_eq!(logs[0]["name"], if cfg!(windows) { "This PC" } else { "This Mac" });
    drop(core); let _ = std::fs::remove_dir_all(d);
}
