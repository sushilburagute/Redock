//! Updates Redock from its Releases page.
//!
//! The page can only ask whether there is an update, download that one and install it. Where
//! it comes from and the key it has to be signed with are in tauri.conf.json. Installing waits
//! for the service to finish, however long that takes, because it may be writing to an iPod.

use std::sync::{Mutex, MutexGuard, TryLockError};
use std::time::Duration;

use serde::Serialize;
use tauri::ipc::Channel;
use tauri::{AppHandle, Manager};
use tauri_plugin_updater::{Error, Update, UpdaterExt};

use crate::service::Service;

const CHECK_LIMIT: Duration = Duration::from_secs(30);
/// How long a download may stand still. There is no limit on all of it.
const SILENCE_LIMIT: Duration = Duration::from_secs(60);

#[derive(Default)]
pub struct Updates {
    found: Mutex<Option<Update>>,
    downloaded: Mutex<Option<(Update, Vec<u8>)>>,
    installing: Mutex<()>,
}

#[derive(Clone, Serialize)]
pub struct Progress {
    done: usize,
    total: Option<u64>,
}

/// Why it didn't work, as a word that the page explains.
type Answer<T> = Result<T, &'static str>;

/// Without a key nothing can be trusted. And a copy that is being worked on isn't installed.
fn set_up(app: &AppHandle) -> bool {
    let key = app
        .config()
        .plugins
        .0
        .get("updater")
        .map(|it| &it["pubkey"]);
    !cfg!(debug_assertions)
        && key
            .and_then(|key| key.as_str())
            .is_some_and(|key| !key.is_empty())
}

#[tauri::command]
pub fn can_update(app: AppHandle) -> bool {
    set_up(&app)
}

/// The version that is out, if it's newer than this one.
#[tauri::command]
pub async fn check_for_update(app: AppHandle) -> Answer<Option<String>> {
    if !set_up(&app) {
        return Err("not_set_up");
    }
    let updater = app
        .updater_builder()
        .timeout(CHECK_LIMIT)
        .configure_client(|client| client.read_timeout(SILENCE_LIMIT))
        .build()
        .map_err(|error| told("check_failed", &error))?;
    let found = match updater.check().await {
        Ok(found) => found,
        // It's out, but not for this kind of computer.
        Err(Error::TargetNotFound(_) | Error::TargetsNotFound(_)) => None,
        Err(error) => return Err(told("check_failed", &error)),
    };
    let version = found.as_ref().map(|update| update.version.clone());
    *held(&app.state::<Updates>().found) = found;
    Ok(version)
}

/// Downloads what the last check found, and refuses it unless it's signed with Redock's key.
#[tauri::command]
pub async fn download_update(app: AppHandle, progress: Channel<Progress>) -> Answer<()> {
    let updates = app.state::<Updates>();
    let update = held(&updates.found).clone().ok_or("download_failed")?;
    let mut done = 0;
    let mut told_at = 0;
    let bytes = update
        .download(
            |more, total| {
                done += more;
                // Often enough for a bar to move, without a message for every few kilobytes.
                if done - told_at >= 512 * 1024 {
                    told_at = done;
                    let _ = progress.send(Progress { done, total });
                }
            },
            || (),
        )
        .await
        .map_err(|error| told(why(&error), &error))?;
    *held(&updates.downloaded) = Some((update, bytes));
    Ok(())
}

/// Closes the service, installs and opens the new Redock. It only returns if that failed, and
/// the service is then closed, so the page has to start it again.
#[tauri::command]
pub async fn install_update(app: AppHandle) -> Answer<()> {
    tauri::async_runtime::spawn_blocking(move || {
        let updates = app.state::<Updates>();
        let _one_at_a_time = match updates.installing.try_lock() {
            Err(TryLockError::WouldBlock) => return Err("installing"),
            Err(TryLockError::Poisoned(lock)) => lock.into_inner(),
            Ok(lock) => lock,
        };
        let (update, bytes) = held(&updates.downloaded).take().ok_or("install_failed")?;
        app.state::<Service>().finish();
        // On Windows this opens the installer and ends Redock. The installer opens it again.
        update
            .install(bytes)
            .map_err(|error| told("install_failed", &error))?;
        app.restart()
    })
    .await
    .unwrap_or(Err("install_failed"))
}

fn why(error: &Error) -> &'static str {
    match error {
        Error::Reqwest(_) | Error::Network(_) | Error::Io(_) => "download_failed",
        _ => "not_genuine",
    }
}

fn told(why: &'static str, error: &Error) -> &'static str {
    eprintln!("The update didn't work, {why}: {error}");
    why
}

/// Nothing is left half done by a crash while one of these is held.
fn held<T>(lock: &Mutex<T>) -> MutexGuard<'_, T> {
    lock.lock().unwrap_or_else(|broken| broken.into_inner())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_bad_signature_is_not_called_a_bad_connection() {
        assert_eq!(why(&Error::Network("404".into())), "download_failed");
        assert_eq!(why(&Error::SignatureUtf8("?".into())), "not_genuine");
    }
}
