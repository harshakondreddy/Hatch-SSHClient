#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]
//! The window, the menu and the glass. Everything else is in the core.
use core_lib::{Core, open};
use serde_json::Value as V;
use std::sync::Arc;
use tauri::{AppHandle, Emitter, Manager, State, ipc::{Channel, InvokeResponseBody}};
#[cfg(not(windows))]
use tauri::menu::{Menu, MenuBuilder, MenuItemBuilder, SubmenuBuilder};

type App<'a> = State<'a, Arc<Core>>;

/// The window hands over one channel. Terminal output and events both use it.
#[tauri::command] fn attach(out: Channel<InvokeResponseBody>, app: App) { app.set_emit(Arc::new(move |id, b| { let mut v = Vec::with_capacity(b.len() + 4); v.extend_from_slice(&id.to_le_bytes()); v.extend_from_slice(b); let _ = out.send(InvokeResponseBody::Raw(v)); })) }
#[tauri::command] fn fast(cmd: String, a: V, app: App) { app.fast(&cmd, &a) }
#[tauri::command] async fn call(cmd: String, a: V, app: App<'_>) -> Result<V, String> { app.inner().clone().call(&cmd, a).await.map_err(|e| format!("{e:#}")) }
#[tauri::command] fn open_url(url: String) { if url.starts_with("https://") || url.starts_with("http://") { open(url.as_ref()) } }
#[tauri::command] fn reveal(h: AppHandle) { if let Ok(d) = h.path().app_data_dir() { open(d.with_file_name("SSHClient").join("hosts.xlsx").as_os_str()) } }
/// The system's own window for choosing files.
#[tauri::command] async fn pick(h: AppHandle) -> Vec<String> { use tauri_plugin_dialog::DialogExt; let (tx, rx) = tokio::sync::oneshot::channel(); h.dialog().file().pick_files(move |f| { let _ = tx.send(f); }); rx.await.ok().flatten().unwrap_or_default().into_iter().filter_map(|p| p.into_path().ok()).map(|p| p.to_string_lossy().into_owned()).collect() }
/// A terminal in a window of its own. The page asks for the terminal once it has loaded.
// async: on Windows, making a window from a command that blocks the main thread never returns.
#[tauri::command] async fn pop(h: AppHandle, id: u32, title: String) -> Result<(), String> {
    let label = format!("t{id}"); if let Some(w) = h.get_webview_window(&label) { let _ = w.set_focus(); return Ok(()) }
    tauri::WebviewWindowBuilder::new(&h, label, tauri::WebviewUrl::App(format!("pop.html?id={id}").into())).title(title).inner_size(900.0, 560.0).min_inner_size(360.0, 200.0).background_throttling(tauri::utils::config::BackgroundThrottlingPolicy::Disabled).build().map(|_| ()).map_err(|e| e.to_string()) }
#[tauri::command] fn pop_join(id: u32, out: Channel<InvokeResponseBody>, app: App) -> Result<V, String> { app.join(id, Arc::new(move |id, b| { let mut v = Vec::with_capacity(b.len() + 4); v.extend_from_slice(&id.to_le_bytes()); v.extend_from_slice(b); let _ = out.send(InvokeResponseBody::Raw(v)); })).map_err(|e| format!("{e:#}")) }
#[tauri::command] fn pop_close(w: tauri::WebviewWindow) { if w.label() != "main" { let _ = w.destroy(); } }
#[tauri::command] fn quit(h: AppHandle) { h.exit(0) }
#[tauri::command] fn fullscreen(w: tauri::WebviewWindow) -> bool { w.is_fullscreen().unwrap_or(false) }

/// Liquid Glass on macOS 26 and later, the standard sidebar material before that. Solid when "Reduce transparency" is on.
#[cfg(target_os = "macos")]
fn glass(w: &tauri::WebviewWindow) { use window_vibrancy::*;
    let solid = objc2_app_kit::NSWorkspace::sharedWorkspace().accessibilityDisplayShouldReduceTransparency();
    if solid || (apply_liquid_glass(w, LiquidGlassOptions::default()).is_err() && apply_vibrancy(w, NSVisualEffectMaterial::Sidebar, None, None).is_err()) { let _ = w.eval("document.body.classList.add('solid')"); } }

/// Windows has no menu bar here: the shortcuts are in ui/win.js.
#[cfg(not(windows))]
fn menu(h: &AppHandle) -> tauri::Result<Menu<tauri::Wry>> {
    let i = |id: &str, t: &str, k: &str| { let b = MenuItemBuilder::with_id(id, t); if k.is_empty() { b } else { b.accelerator(k) }.build(h) };
    MenuBuilder::new(h)
        .item(&SubmenuBuilder::new(h, "Hatch").about(None).separator().item(&i("settings", "Settings", "CmdOrCtrl+,")?).separator().hide().hide_others().show_all().separator().item(&i("quit", "Quit Hatch", "CmdOrCtrl+Q")?).build()?)
        .item(&SubmenuBuilder::new(h, "Shell").item(&i("new", "Servers", "CmdOrCtrl+T")?).item(&i("add", "Add Server", "CmdOrCtrl+N")?).item(&i("palette", "Search", "CmdOrCtrl+K")?).separator().item(&i("right", "Split Right", "CmdOrCtrl+Backslash")?).item(&i("down", "Split Down", "CmdOrCtrl+Shift+Backslash")?).separator().item(&i("close", "Close Terminal", "CmdOrCtrl+W")?).build()?)
        .item(&SubmenuBuilder::new(h, "Edit").undo().redo().separator().cut().copy().paste().select_all().separator().item(&i("find", "Find in Terminal", "CmdOrCtrl+F")?).item(&i("clear", "Clear Terminal", "CmdOrCtrl+Shift+K")?).build()?)
        .item(&SubmenuBuilder::new(h, "View").item(&i("side", "Files", "CmdOrCtrl+B")?).separator().item(&i("bigger", "Bigger Text", "CmdOrCtrl+=")?).item(&i("smaller", "Smaller Text", "CmdOrCtrl+-")?).item(&i("normal", "Normal Text", "CmdOrCtrl+0")?).separator().fullscreen().build()?)
        .item(&SubmenuBuilder::new(h, "Window").minimize().maximize().separator().item(&i("own", "Move Terminal to Own Window", "")?).separator().item(&i("next", "Next Tab", "CmdOrCtrl+Shift+]")?).item(&i("prev", "Previous Tab", "CmdOrCtrl+Shift+[")?).build()?)
        .build()
}

fn main() {
    // A Mac app starts with room for 256 open files, which a busy tunnel or many terminals use up.
    #[cfg(unix)] unsafe { let mut l = std::mem::zeroed::<libc::rlimit>(); if libc::getrlimit(libc::RLIMIT_NOFILE, &mut l) == 0 { l.rlim_cur = l.rlim_max.min(8192); libc::setrlimit(libc::RLIMIT_NOFILE, &l); } }
    let app = tauri::Builder::default()
        .plugin(tauri_plugin_single_instance::init(|h, _, _| if let Some(w) = h.get_webview_window("main") { let _ = w.unminimize(); let _ = w.set_focus(); }))
        .plugin(tauri_plugin_dialog::init())
        // the window comes back where and how big it was, maximized included
        .plugin(tauri_plugin_window_state::Builder::default().build())
        .setup(|a| {
            let data = a.path().app_data_dir()?.with_file_name("SSHClient");
            a.manage(Core::new(a.path().home_dir()?, data, Arc::new(|_, _| {})).map_err(|e| format!("{e:#}"))?);
            let w = tauri::WebviewWindowBuilder::from_config(a.handle(), &a.config().app.windows[0])?.build()?;
            #[cfg(target_os = "macos")] glass(&w); let _ = &w; Ok(())
        })
        .on_menu_event(|h, e| { let id = e.id().0.clone(); // to the window in front, so Cmd+W in one window never closes something in another
            let front = h.webview_windows().into_iter().find(|(_, w)| w.is_focused().unwrap_or(false)).map(|(l, _)| l).filter(|_| id != "quit").unwrap_or_else(|| "main".into());
            if id == "quit" && let Some(w) = h.get_webview_window("main") { let _ = w.set_focus(); } let _ = h.emit_to(front.as_str(), "menu", id); })
        .on_window_event(|w, e| match e {
            tauri::WindowEvent::CloseRequested { api, .. } if w.label() == "main" && w.state::<Arc<Core>>().live() > 0 => { api.prevent_close(); let _ = w.emit_to("main", "menu", "quit"); }
            tauri::WindowEvent::Destroyed => if let Some(id) = w.label().strip_prefix('t').and_then(|n| n.parse().ok()) { w.state::<Arc<Core>>().leave(id) } else if w.label() == "main" { w.app_handle().exit(0) }
            _ => {} })
        .invoke_handler(tauri::generate_handler![attach, fast, call, open_url, reveal, pick, quit, fullscreen, pop, pop_join, pop_close]);
    #[cfg(not(windows))]
    let app = app.menu(menu);
    app.build(tauri::generate_context!()).expect("could not start")
        .run(|h, e| if let tauri::RunEvent::Exit = e { if let Some(c) = h.try_state::<Arc<Core>>() { c.quitting() } });
}
