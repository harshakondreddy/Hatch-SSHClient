//! Test only. Serves the core on a local web socket so the interface can be tested in a browser. Not part of the app.

use futures_util::{SinkExt, StreamExt};
use std::sync::Arc;
use tokio_tungstenite::tungstenite::Message;
#[tokio::main] async fn main() -> anyhow::Result<()> {
    let home: std::path::PathBuf = std::env::var(if cfg!(windows) { "USERPROFILE" } else { "HOME" })?.into(); let core = core_lib::Core::new(home.clone(), home.join("data"), Arc::new(|_, _| {}))?;
    let l = tokio::net::TcpListener::bind(("127.0.0.1", std::env::var("PORT")?.parse::<u16>()?)).await?; println!("ready");
    while let Ok((s, _)) = l.accept().await { let core = core.clone(); tokio::spawn(async move {
        let Ok(ws) = tokio_tungstenite::accept_async(s).await else { return }; let (mut w, mut r) = ws.split(); let (tx, mut rx) = tokio::sync::mpsc::unbounded_channel::<Message>(); let t = tx.clone();
        let emit: core_lib::Emit = Arc::new(move |id, b| { let mut v = id.to_le_bytes().to_vec(); v.extend_from_slice(b); let _ = t.send(Message::binary(v)); }); let mut joined = None;
        tokio::spawn(async move { while let Some(m) = rx.recv().await { if w.send(m).await.is_err() { break } } });
        while let Some(Ok(Message::Text(t))) = r.next().await { let v: serde_json::Value = serde_json::from_str(&t).unwrap(); let cmd = v["cmd"].as_str().unwrap().to_string();
            if cmd == "init" { core.set_emit(emit.clone()) }
            if cmd == "pop_join" { let id = v["a"]["id"].as_u64().unwrap_or(0) as u32; let r = core.join(id, emit.clone()); joined = Some(id); let _ = tx.send(Message::text(match r { Ok(x) => serde_json::json!({"re":v["n"],"ok":x}), Err(e) => serde_json::json!({"re":v["n"],"error":format!("{e:#}")}) }.to_string())); continue }
            if ["input", "size", "ack", "pop_input"].contains(&cmd.as_str()) { core.fast(&cmd, &v["a"]); continue }
            let (core, tx) = (core.clone(), tx.clone()); tokio::spawn(async move { let r = core.call(&cmd, v["a"].clone()).await; let _ = tx.send(Message::text(match r { Ok(x) => serde_json::json!({"re":v["n"],"ok":x}), Err(e) => serde_json::json!({"re":v["n"],"error":format!("{e:#}")}) }.to_string())); }); }
        if let Some(id) = joined { core.leave(id) } }); }
    Ok(())
}
