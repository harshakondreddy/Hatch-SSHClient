//! Tunnels: local, remote and SOCKS. They listen on this Mac only.
use crate::{Core, lock, ssh::{self, Conn}};
use anyhow::{Context, Result, bail};
use serde_json::{Value as V, json};
use std::sync::Arc;
use tokio::{io::{AsyncReadExt, AsyncWriteExt, copy_bidirectional}, net::{TcpListener, TcpStream}, task::JoinHandle};

pub struct Running { pub host: String, task: Option<JoinHandle<()>>, remote: Option<(Arc<Conn>, u32)>, port: Option<u16> }
fn target(t: &str) -> Result<(String, u16)> { let (h, p) = t.rsplit_once(':').context("Write the target as name:port, such as web:80")?; Ok((if h.is_empty() { "localhost".into() } else { h.trim_matches(['[', ']']).into() }, p.parse().context("That port is not a number")?)) }
async fn pipe(c: Arc<Conn>, mut s: TcpStream, h: String, p: u16) -> Result<()> { let ch = c.h.channel_open_direct_tcpip(h, p as u32, "127.0.0.1", 0).await?; copy_bidirectional(&mut ch.into_stream(), &mut s).await?; Ok(()) }
async fn socks(c: Arc<Conn>, mut s: TcpStream) -> Result<()> {
    if s.read_u8().await? != 5 { bail!("not SOCKS5") } let n = s.read_u8().await? as usize; let mut b = vec![0; n]; s.read_exact(&mut b).await?; s.write_all(&[5, 0]).await?;
    let mut q = [0; 4]; s.read_exact(&mut q).await?; let h = match q[3] { 1 => { let mut a = [0; 4]; s.read_exact(&mut a).await?; std::net::Ipv4Addr::from(a).to_string() } 3 => { let n = s.read_u8().await? as usize; let mut a = vec![0; n]; s.read_exact(&mut a).await?; String::from_utf8(a)? } 4 => { let mut a = [0; 16]; s.read_exact(&mut a).await?; std::net::Ipv6Addr::from(a).to_string() } _ => bail!("bad address") }; let p = s.read_u16().await?;
    if q[1] != 1 { s.write_all(&[5, 7, 0, 1, 0, 0, 0, 0, 0, 0]).await?; return Ok(()) }
    match c.h.channel_open_direct_tcpip(h, p as u32, "127.0.0.1", 0).await { Ok(ch) => { s.write_all(&[5, 0, 0, 1, 0, 0, 0, 0, 0, 0]).await?; copy_bidirectional(&mut ch.into_stream(), &mut s).await?; } Err(_) => s.write_all(&[5, 5, 0, 1, 0, 0, 0, 0, 0, 0]).await? } Ok(())
}
/// The server forgets a remote tunnel when the connection goes, so it is shown as off.
pub async fn lost(core: &Core, host: &str) {
    let mut t = core.tunnels.lock().await; let gone: Vec<String> = t.iter().filter(|(_, r)| r.host == host && r.remote.as_ref().is_some_and(|(c, _)| c.h.is_closed())).map(|(i, _)| i.clone()).collect();
    for id in gone { t.remove(&id); core.event(json!({"ev":"tunnel","id":id,"error":"The tunnel stopped: the connection was lost"})) }
}
fn serve(core: &Arc<Core>, id: &str, host: &ssh::Host, l: TcpListener, c: Arc<Conn>, to: Option<(String, u16)>) -> JoinHandle<()> {
    let (core2, tid, h2) = (core.clone(), id.to_string(), host.clone());
    tokio::spawn(async move { let mut c = c; loop { let Ok((s, _)) = l.accept().await else { tokio::time::sleep(std::time::Duration::from_millis(200)).await; continue }; let _ = s.set_nodelay(true); if c.h.is_closed() { match ssh::get(&core2, &h2).await { Ok(n) => c = n, Err(e) => { core2.event(json!({"ev":"tunnel","id":tid,"error":e.to_string()})); continue } } } let (c, to) = (c.clone(), to.clone()); tokio::spawn(async move { let _ = match to { Some((h, p)) => pipe(c, s, h, p).await, None => socks(c, s).await }; }); } })
}
/// "http://name:port/path" as name, port and what stands before and after them.
fn split(url: &str) -> Option<(&str, String, u16, &str)> {
    let (scheme, rest) = url.split_once("://")?; let standard = match scheme { "http" => 80, "https" => 443, _ => return None };
    let end = rest.find(['/', '?', '#']).unwrap_or(rest.len()); let (mut at, tail) = rest.split_at(end); if let Some((_, h)) = at.rsplit_once('@') { at = h }
    let (h, p) = if let Some(v6) = at.strip_prefix('[') { let (h, p) = v6.split_once(']')?; (h, p.strip_prefix(':')) } else { match at.split_once(':') { Some((h, p)) => (h, Some(p)), None => (at, None) } };
    let port = match p { Some(p) => p.parse().ok()?, None => standard }; (!h.is_empty()).then(|| (scheme, h.to_string(), port, tail))
}
/// A link a server printed. This Mac opens it itself when it can reach the address; a server's own "localhost",
/// or a name only the server can reach, goes through a tunnel that lasts as long as its terminals.
pub async fn link(core: &Arc<Core>, host: &str, url: &str) -> Result<V> {
    let (scheme, mut name, port, tail) = split(url).context("That link cannot be opened")?;
    let own = name == "localhost" || name == "0.0.0.0" || name == "::1" || name == "::" || name.starts_with("127.");
    if !own && matches!(tokio::time::timeout(std::time::Duration::from_millis(1500), TcpStream::connect((name.as_str(), port))).await, Ok(Ok(_))) { return Ok(json!({"url":url,"through":false})) }
    if name == "0.0.0.0" || name == "::" { name = "127.0.0.1".into() }
    let id = format!("link:{host}:{name}:{port}");
    // Connected before the list of tunnels is locked: closing any terminal needs that list.
    let ready = if core.tunnels.lock().await.get(&id).and_then(|r| r.port).is_some() { None } else { let h = core.host(host)?; let c = ssh::get(core, &h).await?; Some((h, c)) };
    let _held = ready.as_ref().map(|(_, c)| ssh::hold(c));   // a terminal closing meanwhile leaves it up
    let mut all = core.tunnels.lock().await;
    let local = match all.get(&id).and_then(|r| r.port) { Some(p) => p, None => {
        let (h, c) = match ready { Some(x) => x, None => bail!("The tunnel was just closed. Click the link again") };
        let l = match TcpListener::bind(("127.0.0.1", port)).await { Ok(l) if port >= 1024 => l, _ => TcpListener::bind(("127.0.0.1", 0)).await? }; let local = l.local_addr()?.port();
        let task = serve(core, &id, &h, l, c, Some((name, port))); all.insert(id.clone(), Running { host: h.id, task: Some(task), remote: None, port: Some(local) }); local } };
    // The address, not "localhost": a browser may try ::1 first, where something else on this Mac can be listening.
    Ok(json!({"url":format!("{scheme}://127.0.0.1:{local}{tail}"),"through":true}))
}
/// The last terminal of a server closed: its link tunnels go.
pub async fn unlink(core: &Core, host: &str) {
    let start = format!("link:{host}:"); let mine: Vec<Running> = { let mut t = core.tunnels.lock().await; let ids: Vec<String> = t.keys().filter(|i| i.starts_with(&start)).cloned().collect(); ids.iter().filter_map(|i| t.remove(i)).collect() };
    if mine.is_empty() { return }
    for r in mine { if let Some(t) = r.task { t.abort() } }
    ssh::release(core, host).await
}
pub async fn set(core: &Arc<Core>, id: &str, on: bool) -> Result<V> {
    // Every switch gets a number, so one that was still connecting knows it has been overtaken.
    let turn = { let mut t = lock(&core.turns); let n = t.entry(id.to_string()).or_default(); *n += 1; *n };
    let old = core.tunnels.lock().await.remove(id); if let Some(r) = old { if let Some(t) = r.task { t.abort() } if let Some((c, p)) = r.remote { lock(&c.forwards).remove(&p); let _ = c.h.cancel_tcpip_forward("127.0.0.1", p).await; } if !on { ssh::release(core, &r.host).await } } if !on { return Ok(V::Null) }
    let row = lock(&core.store).rows("Tunnels").into_iter().find(|r| r["id"] == id).context("That tunnel is gone")?; let g = |k: &str| row.get(k).cloned().unwrap_or_default();
    let host = core.host(&g("host"))?; let c = ssh::get(core, &host).await?; let _held = ssh::hold(&c); let port: u16 = g("local").rsplit(':').next().unwrap_or("").parse().context("The local port is not a number")?; let kind = g("kind");
    let r = if kind == "Remote" { let (h, p) = target(&g("target"))?; let mut tries = 0; let got = loop { match c.h.tcpip_forward("127.0.0.1", port as u32).await { Ok(x) => break x, Err(_) => { if lock(&core.turns).get(id) != Some(&turn) { return Ok(V::Null) } if tries == 5 { bail!("{} did not allow port {port}", host.name) } tries += 1; tokio::time::sleep(std::time::Duration::from_millis(200)).await } } }; let real = if port == 0 { got } else { port as u32 }; lock(&c.forwards).insert(real, (h, p)); Running { host: host.id, task: None, remote: Some((c, real)), port: None } }
    else { // A switch flicked off and on again may still find the listener of its earlier turn for a moment.
        let mut tries = 0; let l = loop { match TcpListener::bind(("127.0.0.1", port)).await { Ok(l) => break l, Err(_) => { if lock(&core.turns).get(id) != Some(&turn) { return Ok(V::Null) } if tries == 10 { bail!("Port {port} is already in use on {}", crate::os::HERE) } tries += 1; tokio::time::sleep(std::time::Duration::from_millis(100)).await } } };
        let to = if kind == "SOCKS" { None } else { Some(target(&g("target"))?) };
        let task = serve(core, id, &host, l, c, to); Running { host: host.id, task: Some(task), remote: None, port: None } };
    let mut all = core.tunnels.lock().await;
    if lock(&core.turns).get(id) != Some(&turn) { drop(all); if let Some(t) = r.task { t.abort() } if let Some((c, p)) = r.remote { lock(&c.forwards).remove(&p); let _ = c.h.cancel_tcpip_forward("127.0.0.1", p).await; } ssh::release(core, &r.host).await; return Ok(V::Null) }
    all.insert(id.into(), r); Ok(V::Null)
}
#[cfg(test)]
#[path = "unit/tunnels.rs"]
mod unit;
