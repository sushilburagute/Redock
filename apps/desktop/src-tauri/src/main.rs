#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

mod service;

use service::Service;
use tauri::{Manager, RunEvent};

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
        .invoke_handler(tauri::generate_handler![service::service_address])
        .setup(|app| {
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
