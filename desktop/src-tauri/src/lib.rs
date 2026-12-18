//! Hibr desktop shell. The UI talks to the local Hibr REST API; this side starts that API
//! (`hibr serve`) when it is not already running, and stops it again when the app closes.

use std::net::{SocketAddr, TcpStream};
use std::path::PathBuf;
use std::process::{Child, Command, Stdio};
use std::sync::Mutex;
use std::time::Duration;

use serde::Serialize;
use tauri::{Manager, RunEvent};

#[cfg(windows)]
use std::os::windows::process::CommandExt;
#[cfg(windows)]
const CREATE_NO_WINDOW: u32 = 0x0800_0000;

#[derive(Default)]
struct Server(Mutex<Option<Child>>);

#[derive(Serialize)]
struct ServerInfo {
    running: bool,
    started_by_app: bool,
    bin: Option<String>,
    error: Option<String>,
}

#[derive(Serialize)]
struct Defaults {
    bin: Option<String>,
    home: Option<String>,
    start_hash: Option<String>,
}

/// Stop a child and everything it started. On Windows `hibr.exe` is a launcher that runs python.exe
/// as its own child, so killing only the launcher would leave the API running.
fn kill_tree(child: &mut Child) {
    #[cfg(windows)]
    {
        let _ = Command::new("taskkill")
            .args(["/T", "/F", "/PID", &child.id().to_string()])
            .stdout(Stdio::null())
            .stderr(Stdio::null())
            .creation_flags(CREATE_NO_WINDOW)
            .status();
    }
    let _ = child.kill();
    let _ = child.wait();
}

fn port_open(port: u16) -> bool {
    let addr = SocketAddr::from(([127, 0, 0, 1], port));
    TcpStream::connect_timeout(&addr, Duration::from_millis(300)).is_ok()
}

/// Where `hibr` is likely installed: HIBR_BIN, PATH, then common conda environments.
fn find_hibr() -> Option<String> {
    if let Ok(bin) = std::env::var("HIBR_BIN") {
        return Some(bin);
    }
    let exe = if cfg!(windows) { "hibr.exe" } else { "hibr" };
    if let Some(paths) = std::env::var_os("PATH") {
        for dir in std::env::split_paths(&paths) {
            let candidate = dir.join(exe);
            if candidate.exists() {
                return Some(candidate.to_string_lossy().into_owned());
            }
        }
    }
    // Apps opened from the macOS Dock or a Linux menu do not get the shell's PATH, so also look where
    // pip, pipx, Homebrew and conda usually put the command.
    let home = std::env::var_os(if cfg!(windows) { "USERPROFILE" } else { "HOME" }).map(PathBuf::from)?;
    let sub = if cfg!(windows) { "Scripts" } else { "bin" };
    let mut candidates = vec![home.join(".local").join("bin").join(exe)];
    if !cfg!(windows) {
        candidates.push(PathBuf::from("/opt/homebrew/bin").join(exe));
        candidates.push(PathBuf::from("/usr/local/bin").join(exe));
    }
    for base in ["miniconda3", "anaconda3", "miniforge3"] {
        candidates.push(home.join(base).join("envs").join("ocrhub").join(sub).join(exe));
        candidates.push(home.join(base).join(sub).join(exe));
    }
    candidates.into_iter().find(|c| c.exists()).map(|c| c.to_string_lossy().into_owned())
}

#[tauri::command]
fn defaults() -> Defaults {
    Defaults {
        bin: find_hibr(),
        home: std::env::var("HIBR_HOME").ok(),
        start_hash: std::env::var("HIBR_UI_HASH").ok(),
    }
}

/// Start `hibr serve` unless something already listens on the port.
#[tauri::command]
fn start_server(state: tauri::State<Server>, bin: Option<String>, home: Option<String>, port: u16) -> ServerInfo {
    if port_open(port) {
        return ServerInfo { running: true, started_by_app: state.0.lock().unwrap().is_some(), bin, error: None };
    }
    let Some(bin) = bin.filter(|b| !b.trim().is_empty()).or_else(find_hibr) else {
        return ServerInfo {
            running: false,
            started_by_app: false,
            bin: None,
            error: Some("The `hibr` command was not found. Install it (pip install hibr[all]) or set its path in Settings.".into()),
        };
    };
    let mut cmd = Command::new(&bin);
    cmd.args(["serve", "--port", &port.to_string()]).stdin(Stdio::null()).stdout(Stdio::null()).stderr(Stdio::null());
    if let Some(home) = home.filter(|h| !h.trim().is_empty()) {
        cmd.env("HIBR_HOME", home);
    }
    cmd.env("PYTHONIOENCODING", "utf-8");
    #[cfg(windows)]
    cmd.creation_flags(CREATE_NO_WINDOW);
    match cmd.spawn() {
        Ok(child) => {
            *state.0.lock().unwrap() = Some(child);
            ServerInfo { running: false, started_by_app: true, bin: Some(bin), error: None }
        }
        Err(e) => ServerInfo { running: false, started_by_app: false, bin: Some(bin.clone()), error: Some(format!("Could not start {bin}: {e}")) },
    }
}

#[tauri::command]
fn stop_server(state: tauri::State<Server>) {
    if let Some(mut child) = state.0.lock().unwrap().take() {
        kill_tree(&mut child);
    }
}

#[tauri::command]
fn save_bytes(path: String, data: Vec<u8>) -> Result<(), String> {
    std::fs::write(&path, data).map_err(|e| e.to_string())
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .plugin(tauri_plugin_dialog::init())
        .plugin(tauri_plugin_opener::init())
        .manage(Server::default())
        .invoke_handler(tauri::generate_handler![defaults, start_server, stop_server, save_bytes])
        .build(tauri::generate_context!())
        .expect("error while building Hibr")
        .run(|app, event| {
            if let RunEvent::Exit = event {
                // Stop the API we started; leave one the user started themselves alone.
                if let Some(mut child) = app.state::<Server>().0.lock().unwrap().take() {
                    kill_tree(&mut child);
                }
            }
        });
}
