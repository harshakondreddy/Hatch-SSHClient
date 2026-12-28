#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]
//! The window, the menu and the glass. Everything else is in the core.
use core_lib::Core;
use serde_json::Value as V;
use std::sync::Arc;
use tauri::{AppHandle, Emitter, Manager, State, ipc::{Channel, InvokeResponseBody}, menu::{Menu, MenuBuilder, MenuItemBuilder, SubmenuBuilder}};

type App<'a> = State<'a, Arc<Core>>;

/// The window hands over one channel. Terminal output and events both use it.
#[tauri::command] fn attach(out: Channel<InvokeResponseBody>, app: App) { app.set_emit(Arc::new(move |id, b| { let mut v = Vec::with_capacity(b.len() + 4); v.extend_from_slice(&id.to_le_bytes()); v.extend_from_slice(b); let _ = out.send(InvokeResponseBody::Raw(v)); })) }
#[tauri::command] fn fast(cmd: String, a: V, app: App) { app.fast(&cmd, &a) }
#[tauri::command] async fn call(cmd: String, a: V, app: App<'_>) -> Result<V, String> { app.inner().clone().call(&cmd, a).await.map_err(|e| format!("{e:#}")) }
#[tauri::command] fn open_url(url: String) { if url.starts_with("https://") || url.starts_with("http://") { let _ = std::process::Command::new("open").arg("--").arg(url).spawn(); } }
#[tauri::command] fn reveal(h: AppHandle) { if let Ok(d) = h.path().app_data_dir() { let _ = std::process::Command::new("open").arg(d.with_file_name("SSHClient").join("hosts.xlsx")).spawn(); } }
/// The Mac's own window for choosing files.
#[tauri::command] async fn pick(h: AppHandle) -> Vec<String> { use tauri_plugin_dialog::DialogExt; let (tx, rx) = tokio::sync::oneshot::channel(); h.dialog().file().pick_files(move |f| { let _ = tx.send(f); }); rx.await.ok().flatten().unwrap_or_default().into_iter().filter_map(|p| p.into_path().ok()).map(|p| p.to_string_lossy().into_owned()).collect() }
#[tauri::command] fn quit(h: AppHandle) { h.exit(0) }
#[tauri::command] fn fullscreen(w: tauri::WebviewWindow) -> bool { w.is_fullscreen().unwrap_or(false) }

/// Liquid Glass on macOS 26 and later, the standard sidebar material before that. Solid when "Reduce transparency" is on.
#[cfg(target_os = "macos")]
fn glass(w: &tauri::WebviewWindow) { use window_vibrancy::*;
    let solid = objc2_app_kit::NSWorkspace::sharedWorkspace().accessibilityDisplayShouldReduceTransparency();
    if solid || (apply_liquid_glass(w, LiquidGlassOptions::default()).is_err() && apply_vibrancy(w, NSVisualEffectMaterial::Sidebar, None, None).is_err()) { let _ = w.eval("document.body.classList.add('solid')"); } }

fn menu(h: &AppHandle) -> tauri::Result<Menu<tauri::Wry>> {
    let i = |id: &str, t: &str, k: &str| { let b = MenuItemBuilder::with_id(id, t); if k.is_empty() { b } else { b.accelerator(k) }.build(h) };
    MenuBuilder::new(h)
        .item(&SubmenuBuilder::new(h, "Hatch").about(None).separator().item(&i("settings", "Settings", "CmdOrCtrl+,")?).separator().hide().hide_others().show_all().separator().item(&i("quit", "Quit Hatch", "CmdOrCtrl+Q")?).build()?)
        .item(&SubmenuBuilder::new(h, "Shell").item(&i("new", "Servers", "CmdOrCtrl+T")?).item(&i("add", "Add Server", "CmdOrCtrl+N")?).item(&i("palette", "Search", "CmdOrCtrl+K")?).separator().item(&i("right", "Split Right", "CmdOrCtrl+Backslash")?).item(&i("down", "Split Down", "CmdOrCtrl+Shift+Backslash")?).separator().item(&i("close", "Close Terminal", "CmdOrCtrl+W")?).build()?)
        .item(&SubmenuBuilder::new(h, "Edit").undo().redo().separator().cut().copy().paste().select_all().separator().item(&i("find", "Find in Terminal", "CmdOrCtrl+F")?).item(&i("clear", "Clear Terminal", "CmdOrCtrl+Shift+K")?).build()?)
        .item(&SubmenuBuilder::new(h, "View").item(&i("side", "Files", "CmdOrCtrl+B")?).separator().item(&i("bigger", "Bigger Text", "CmdOrCtrl+=")?).item(&i("smaller", "Smaller Text", "CmdOrCtrl+-")?).item(&i("normal", "Normal Text", "CmdOrCtrl+0")?).separator().fullscreen().build()?)
        .item(&SubmenuBuilder::new(h, "Window").minimize().maximize().separator().item(&i("next", "Next Tab", "CmdOrCtrl+Shift+]")?).item(&i("prev", "Previous Tab", "CmdOrCtrl+Shift+[")?).build()?)
        .build()
}

fn main() {
    // A Mac app starts with room for 256 open files, which a busy tunnel or many terminals use up.
    #[cfg(unix)] unsafe { let mut l = std::mem::zeroed::<libc::rlimit>(); if libc::getrlimit(libc::RLIMIT_NOFILE, &mut l) == 0 { l.rlim_cur = l.rlim_max.min(8192); libc::setrlimit(libc::RLIMIT_NOFILE, &l); } }
    tauri::Builder::default()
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
        .menu(menu)
        .on_menu_event(|h, e| { let _ = h.emit("menu", e.id().0.clone()); })
        .on_window_event(|w, e| if let tauri::WindowEvent::CloseRequested { api, .. } = e { if w.state::<Arc<Core>>().live() > 0 { api.prevent_close(); let _ = w.emit("menu", "quit"); } })
        .invoke_handler(tauri::generate_handler![attach, fast, call, open_url, reveal, pick, quit, fullscreen])
        .build(tauri::generate_context!()).expect("could not start")
        .run(|h, e| if let tauri::RunEvent::Exit = e { if let Some(c) = h.try_state::<Arc<Core>>() { c.quitting() } });
}
