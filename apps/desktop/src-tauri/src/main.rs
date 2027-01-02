#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

mod service;
mod updates;

use service::Service;
use std::time::Duration;
use tauri::{Manager, RunEvent};
use updates::Updates;

/// The page shows its window itself, once it has the theme's colours. If it can't, the owner
/// still gets a window that says why.
const SHOW_ANYWAY: Duration = Duration::from_secs(5);

fn main() {
    tauri::Builder::default()
        // Opening Redock again shows the window that is already there.
        .plugin(tauri_plugin_single_instance::init(|app, _, _| {
            if let Some(window) = app.get_webview_window("main") {
                let _ = window.unminimize();
                let _ = window.set_focus();
            }
        }))
        .plugin(tauri_plugin_dialog::init())
        .plugin(tauri_plugin_opener::init())
        .plugin(tauri_plugin_updater::Builder::new().build())
        .invoke_handler(tauri::generate_handler![
            service::service_address,
            service::restart_service,
            updates::can_update,
            updates::check_for_update,
            updates::download_update,
            updates::install_update
        ])
        .setup(|app| {
            if let Some(window) = app.get_webview_window("main") {
                std::thread::spawn(move || {
                    std::thread::sleep(SHOW_ANYWAY);
                    if let Ok(false) = window.is_visible() {
                        let _ = window.show();
                    }
                });
            }
            app.manage(Updates::default());
            app.manage(Service::start(app.handle()));
            Ok(())
        })
        .build(tauri::generate_context!())
        .expect("Redock's window couldn't be created")
        .run(|app, event| {
            if let RunEvent::Exit = event {
                app.state::<Service>().stop();
            }
        });
}
