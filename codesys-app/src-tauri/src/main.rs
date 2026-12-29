#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use std::fs;
// use std::os::windows::process::CommandExt;
use std::path::PathBuf;
use std::process::{Child, Command};
use std::sync::Mutex;

use serde::{Deserialize, Serialize};
use tauri::{Manager, RunEvent, WindowEvent};
// 用来保存子进程句柄
struct BackendProcess(Mutex<Option<Child>>);

#[derive(Debug, Clone, Serialize, Deserialize)]
struct LlmSettings {
    api_key: String,
    base_url: String,
    model_name: String,
}

fn runtime_dir() -> PathBuf {
    if let Some(local_app_data) = std::env::var_os("LOCALAPPDATA") {
        PathBuf::from(local_app_data).join("codesys-app")
    } else {
        std::env::var_os("USERPROFILE")
            .map(PathBuf::from)
            .unwrap_or_else(|| PathBuf::from("."))
            .join("AppData")
            .join("Local")
            .join("codesys-app")
    }
}

fn config_path() -> PathBuf {
    runtime_dir().join(".fast-agent").join("fast-agent.yaml")
}

fn secrets_path() -> PathBuf {
    runtime_dir()
        .join("fast-agent-home")
        .join("fast-agent.secrets.yaml")
}

fn read_file(path: PathBuf) -> String {
    fs::read_to_string(path).unwrap_or_default()
}

fn read_yaml_value(content: &str, key: &str) -> String {
    for line in content.lines() {
        let trimmed = line.trim();
        if let Some(rest) = trimmed.strip_prefix(&format!("{key}:")) {
            return rest.trim().trim_matches('"').to_string();
        }
    }

    String::new()
}

fn is_llm_configured_inner() -> bool {
    let config = read_file(config_path());
    let secrets = read_file(secrets_path());

    let default_model = read_yaml_value(&config, "default_model");
    let base_url = read_yaml_value(&config, "base_url");
    let api_key = read_yaml_value(&secrets, "api_key");

    !default_model.trim().is_empty() && !base_url.trim().is_empty() && !api_key.trim().is_empty()
}

#[tauri::command]
fn is_llm_configured() -> bool {
    is_llm_configured_inner()
}

#[tauri::command]
fn get_llm_settings() -> LlmSettings {
    let config = read_file(config_path());
    let secrets = read_file(secrets_path());

    let default_model = read_yaml_value(&config, "default_model");
    let model_name = default_model
        .strip_prefix("generic.")
        .unwrap_or(&default_model)
        .to_string();

    LlmSettings {
        api_key: read_yaml_value(&secrets, "api_key"),
        base_url: read_yaml_value(&config, "base_url"),
        model_name,
    }
}

#[tauri::command]
fn save_llm_settings(api_key: String, base_url: String, model_name: String) -> Result<(), String> {
    let api_key = api_key.trim();
    let base_url = base_url.trim();
    let model_name = model_name.trim();

    if api_key.is_empty() || base_url.is_empty() || model_name.is_empty() {
        return Err("API Key、Base URL 和模型名称不能为空".to_string());
    }

    let config = format!("default_model: generic.{model_name}\ngeneric:\n  base_url: {base_url}\n");

    let secrets = format!("generic:\n  api_key: \"{api_key}\"\n");

    let config_path = config_path();
    let secrets_path = secrets_path();

    if let Some(parent) = config_path.parent() {
        fs::create_dir_all(parent).map_err(|e| e.to_string())?;
    }

    if let Some(parent) = secrets_path.parent() {
        fs::create_dir_all(parent).map_err(|e| e.to_string())?;
    }

    fs::write(config_path, config).map_err(|e| e.to_string())?;
    fs::write(secrets_path, secrets).map_err(|e| e.to_string())?;

    Ok(())
}

fn backend_exe_path(app_handle: &tauri::AppHandle) -> Result<PathBuf, String> {
    if cfg!(debug_assertions) {
        let current_exe = std::env::current_exe().map_err(|e| e.to_string())?;
        let project_root = current_exe
            .parent()
            .and_then(|p| p.parent())
            .and_then(|p| p.parent())
            .ok_or_else(|| "无法定位项目根目录".to_string())?;

        Ok(project_root
            .join("binaries")
            .join("codesys-assistant-x86_64-pc-windows-msvc.exe"))
    } else {
        let resource_dir = app_handle
            .path()
            .resource_dir()
            .map_err(|e| e.to_string())?;

        Ok(resource_dir.join("codesys-assistant.exe"))
    }
}

fn start_backend_process(
    app_handle: &tauri::AppHandle,
    backend_process: &BackendProcess,
) -> Result<(), String> {
    {
        let mut guard = backend_process.0.lock().map_err(|e| e.to_string())?;
        if let Some(child) = guard.as_mut() {
            match child.try_wait() {
                Ok(Some(_)) => {
                    guard.take();
                }
                Ok(None) => return Ok(()),
                Err(e) => return Err(format!("Failed to inspect Python backend: {e}")),
            }
        }
    }

    let backend_exe = backend_exe_path(app_handle)?;
    let exe_dir = backend_exe
        .parent()
        .ok_or_else(|| "无法获取 exe 所在目录".to_string())?;

    let mut command = Command::new(&backend_exe);
    command.current_dir(exe_dir);

    #[cfg(all(windows, not(debug_assertions)))]
    {
        use std::os::windows::process::CommandExt;
        command.creation_flags(0x08000000);
    }

    let child = command
        .spawn()
        .map_err(|e| format!("启动 Python 后端失败: {e}"))?;

    backend_process
        .0
        .lock()
        .map_err(|e| e.to_string())?
        .replace(child);

    println!("Python 后端已启动: {:?}", backend_exe);

    Ok(())
}

fn stop_backend_process(backend_process: &BackendProcess) -> Result<(), String> {
    let child = backend_process.0.lock().map_err(|e| e.to_string())?.take();

    if let Some(mut child) = child {
        match child.try_wait() {
            Ok(Some(_)) => return Ok(()),
            Ok(None) => {}
            Err(e) => return Err(format!("Failed to inspect Python backend: {e}")),
        }

        child
            .kill()
            .map_err(|e| format!("Failed to stop Python backend: {e}"))?;
        child
            .wait()
            .map_err(|e| format!("Failed to wait for Python backend exit: {e}"))?;

        println!("Python backend stopped");
    }

    Ok(())
}

#[tauri::command]
fn start_backend(
    app_handle: tauri::AppHandle,
    backend_process: tauri::State<BackendProcess>,
) -> Result<(), String> {
    start_backend_process(&app_handle, &backend_process)
}

#[tauri::command]
fn restart_backend(
    app_handle: tauri::AppHandle,
    backend_process: tauri::State<BackendProcess>,
) -> Result<(), String> {
    stop_backend_process(&backend_process)?;
    start_backend_process(&app_handle, &backend_process)
}

fn main() {
    tauri::Builder::default()
        .manage(BackendProcess(Mutex::new(None)))
        .invoke_handler(tauri::generate_handler![
            is_llm_configured,
            get_llm_settings,
            save_llm_settings,
            start_backend,
            restart_backend
        ])
        .on_window_event(|window, event| {
            if matches!(event, WindowEvent::CloseRequested { .. }) {
                if let Err(e) = stop_backend_process(&window.state::<BackendProcess>()) {
                    eprintln!("Failed to stop Python backend: {}", e);
                }
            }
        })
        .setup(|app| {
            let app_handle = app.handle().clone();

            if is_llm_configured_inner() {
                let backend_process = app.state::<BackendProcess>();
                start_backend_process(&app_handle, &backend_process)?;

                if let Some(window) = app.get_webview_window("main") {
                    let _ = window.eval("window.location.replace('index.html')");
                }
            } else if let Some(window) = app.get_webview_window("main") {
                let _ = window.eval("window.location.replace('setup.html')");
            }

            Ok(())
        })
        .build(tauri::generate_context!())
        .expect("运行 Tauri 应用失败")
        .run(|app_handle, event| {
            if let RunEvent::ExitRequested { .. } | RunEvent::Exit = event {
                if let Err(e) = stop_backend_process(&app_handle.state::<BackendProcess>()) {
                    eprintln!("Failed to stop Python backend: {}", e);
                }
                return;
            }
        });
}
