#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

mod service;

use service::Service;
use tauri::{Manager, RunEvent, Theme, window::Color};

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
        .invoke_handler(tauri::generate_handler![service::service_address])
        .setup(|app| {
            // The window starts dark. Matching Windows here avoids a dark flash in light mode.
            if let Some(window) = app.get_webview_window("main")
                && let Ok(Theme::Light) = window.theme()
            {
                let _ = window.set_background_color(Some(Color(0xf4, 0xf5, 0xf6, 0xff)));
            }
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
