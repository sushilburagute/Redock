//! Starts the Python service and stops it again.
//!
//! The service stops when its standard input closes. Windows closes it even if this app
//! crashes, and the service then finishes safely by itself. That matters once it writes to
//! an iPod, so it is never simply killed unless it stops responding.

use std::io::{BufRead, BufReader, Write};
use std::path::PathBuf;
use std::process::{Child, ChildStdin, Command, Stdio};
use std::sync::{Arc, Condvar, Mutex};
use std::time::{Duration, Instant};

use serde::{Deserialize, Serialize};
use tauri::{AppHandle, Manager};

const START_LIMIT: Duration = Duration::from_secs(60);
const STOP_LIMIT: Duration = Duration::from_secs(20);

#[derive(Clone, Serialize)]
pub struct Address {
    port: u16,
    token: String,
}

/// What the service says on standard output, one JSON object a line.
#[derive(Deserialize)]
#[serde(tag = "event", rename_all = "snake_case")]
enum Message {
    Listening { port: u16 },
    Failed { reason: String },
}

type Started = Result<Address, String>;
/// Empty until the service has said something. Each launch has its own.
type Outcome = Arc<(Mutex<Option<Started>>, Condvar)>;

#[derive(Default)]
pub struct Service {
    started: Mutex<Outcome>,
    running: Mutex<Option<(Child, ChildStdin)>>,
    /// Held while starting again, so that two requests can't start two services.
    restarting: Mutex<()>,
}

impl Service {
    pub fn start(app: &AppHandle) -> Self {
        let service = Self::default();
        service.begin(app);
        service
    }

    fn begin(&self, app: &AppHandle) {
        if let Err(error) = self.launch(app) {
            eprintln!("The service didn't start: {error}");
            settle(&self.outcome(), Err("not_started".into()));
        }
    }

    /// Stops the service the way closing Redock does, letting it finish, and starts a new one.
    fn restart(&self, app: &AppHandle) {
        let _one_at_a_time = self.restarting.lock().unwrap();
        self.stop();
        *self.started.lock().unwrap() = Outcome::default();
        self.begin(app);
    }

    fn outcome(&self) -> Outcome {
        Arc::clone(&self.started.lock().unwrap())
    }

    fn launch(&self, app: &AppHandle) -> Result<(), Box<dyn std::error::Error>> {
        let token = new_token()?;
        let mut child = command(app)?
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .spawn()?;
        let mut input = child.stdin.take().ok_or("no standard input")?;
        let output = child.stdout.take().ok_or("no standard output")?;
        writeln!(input, "{token}")?;
        *self.running.lock().unwrap() = Some((child, input));

        let started = self.outcome();
        std::thread::spawn(move || {
            for line in BufReader::new(output).lines().map_while(Result::ok) {
                match serde_json::from_str(&line) {
                    Ok(Message::Listening { port }) => {
                        let token = token.clone();
                        settle(&started, Ok(Address { port, token }));
                    }
                    Ok(Message::Failed { reason }) => settle(&started, Err(reason)),
                    Err(_) => eprintln!("service: {line}"),
                }
            }
            settle(&started, Err("not_started".into()));
        });
        Ok(())
    }

    /// Waits until the service is listening, or says why it isn't.
    fn address(started: &(Mutex<Option<Started>>, Condvar)) -> Started {
        let (outcome, changed) = started;
        let (outcome, _) = changed
            .wait_timeout_while(outcome.lock().unwrap(), START_LIMIT, |o| o.is_none())
            .unwrap();
        outcome.clone().unwrap_or(Err("not_started".into()))
    }

    pub fn stop(&self) {
        let Some((mut child, input)) = self.running.lock().unwrap().take() else {
            return;
        };
        drop(input);
        let asked = Instant::now();
        while asked.elapsed() < STOP_LIMIT {
            match child.try_wait() {
                Ok(None) => std::thread::sleep(Duration::from_millis(50)),
                _ => return,
            }
        }
        let _ = child.kill();
        let _ = child.wait();
    }

    /// Asks the service to stop and waits until it has, without ever ending it by force. If the
    /// owner closes Redock meanwhile, the service still finishes by itself.
    pub fn finish(&self) {
        let _not_while_restarting = self.restarting.lock().unwrap();
        let running = self.running.lock().unwrap().take();
        if let Some((mut child, input)) = running {
            drop(input);
            let _ = child.wait();
        }
    }
}

/// Only the first outcome counts.
fn settle(started: &(Mutex<Option<Started>>, Condvar), outcome: Started) {
    let (slot, changed) = started;
    slot.lock().unwrap().get_or_insert(outcome);
    changed.notify_all();
}

fn new_token() -> Result<String, getrandom::Error> {
    let mut bytes = [0u8; 32];
    getrandom::fill(&mut bytes)?;
    Ok(bytes.iter().map(|byte| format!("{byte:02x}")).collect())
}

fn command(app: &AppHandle) -> Result<Command, tauri::Error> {
    let mut command = if cfg!(debug_assertions) {
        let root = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../../../service");
        let python = if cfg!(windows) {
            ".venv/Scripts/python.exe"
        } else {
            ".venv/bin/python"
        };
        let mut command = Command::new(root.join(python));
        command.current_dir(&root).args(["-m", "redock", "--dev"]);
        // Set REDOCK_SAMPLE=1500 to develop with made-up music and a made-up iPod.
        if let Ok(songs) = std::env::var("REDOCK_SAMPLE") {
            command.args(["--sample", &songs]);
        }
        command.env_remove("REDOCK_DEV_TOKEN");
        command
    } else {
        let name = if cfg!(windows) {
            "redock-service.exe"
        } else {
            "redock-service"
        };
        Command::new(app.path().resource_dir()?.join("service").join(name))
    };
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        const CREATE_NO_WINDOW: u32 = 0x0800_0000;
        command.creation_flags(CREATE_NO_WINDOW);
    }
    Ok(command)
}

#[tauri::command]
pub async fn service_address(app: AppHandle) -> Started {
    let started = app.state::<Service>().outcome();
    tauri::async_runtime::spawn_blocking(move || Service::address(&started))
        .await
        .unwrap_or(Err("not_started".into()))
}

/// For when the service couldn't start, or stopped answering.
#[tauri::command]
pub async fn restart_service(app: AppHandle) -> Started {
    tauri::async_runtime::spawn_blocking(move || {
        let service = app.state::<Service>();
        service.restart(&app);
        Service::address(&service.outcome())
    })
    .await
    .unwrap_or(Err("not_started".into()))
}
