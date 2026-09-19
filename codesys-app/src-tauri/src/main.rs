#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use std::path::PathBuf;
use std::process::{Child, Command};
use std::os::windows::process::CommandExt;
use std::sync::Mutex;
use tauri::{Manager, RunEvent};

// 用来保存子进程句柄
struct BackendProcess(Mutex<Option<Child>>);

fn main() {
    tauri::Builder::default()
        .manage(BackendProcess(Mutex::new(None)))   // ⬅️ 新增：注册全局状态
        .setup(|app| {
            let app_handle = app.handle().clone();

            // 1. 动态获取后端 exe 的路径
            let backend_exe = if cfg!(debug_assertions) {
                let current_exe = std::env::current_exe().expect("无法获取当前 exe 路径");
                let project_root = current_exe
                    .parent()
                    .and_then(|p| p.parent())
                    .and_then(|p| p.parent())
                    .expect("无法定位项目根目录");
                project_root
                    .join("binaries")
                    .join("codesys-assistant-x86_64-pc-windows-msvc.exe")
            } else {
                let resource_dir = app_handle
                    .path()
                    .resource_dir()
                    .expect("无法获取资源目录");
                resource_dir.join("codesys-assistant.exe")
            };

            // 2. 获取 exe 所在的目录
            let exe_dir = backend_exe.parent().expect("无法获取 exe 所在目录");

            // 3. 启动 Python 后端
            match Command::new(&backend_exe)
                .current_dir(exe_dir)
                .creation_flags(0x08000000) // CREATE_NO_WINDOW
                .spawn()
            {
                Ok(child) => {
                    println!("✅ Python 后端已启动: {:?}", backend_exe);
                    // ⬅️ 关键：把 child 存进全局状态
                    app.state::<BackendProcess>()
                        .0
                        .lock()
                        .unwrap()
                        .replace(child);
                }
                Err(e) => {
                    eprintln!("❌ 启动 Python 后端失败: {:?}，错误: {}", backend_exe, e);
                }
            }

            Ok(())
        })
        .build(tauri::generate_context!())
        .expect("运行 Tauri 应用失败")
        .run(|app_handle, event| {
            // ⬅️ 关键：应用退出时杀掉子进程
            if let RunEvent::ExitRequested { .. } | RunEvent::Exit = event {
                if let Some(mut child) = app_handle
                    .state::<BackendProcess>()
                    .0
                    .lock()
                    .unwrap()
                    .take()
                {
                    match child.kill() {
                        Ok(_) => println!("🛑 Python 后端已关闭"),
                        Err(e) => eprintln!("⚠️ 关闭 Python 后端失败: {}", e),
                    }
                    // 回收僵尸进程
                    let _ = child.wait();
                }
            }
        });
}