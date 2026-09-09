#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use std::path::PathBuf;
use std::process::Command;
use std::os::windows::process::CommandExt; // 新增：用于 creation_flags
use tauri::Manager;

fn main() {
    tauri::Builder::default()
        .setup(|app| {
            let app_handle = app.handle();

            // 1. 动态获取后端 exe 的路径
            let backend_exe = if cfg!(debug_assertions) {
                // 开发模式：从当前 exe 推导项目根目录，再找到 binaries 下的 exe（带平台后缀）
                let current_exe = std::env::current_exe().expect("无法获取当前 exe 路径");
                let project_root = current_exe
                    .parent() // target/debug/ 或 target/release/
                    .and_then(|p| p.parent()) // target/
                    .and_then(|p| p.parent()) // 项目根目录（codesys-app/）
                    .expect("无法定位项目根目录");
                project_root
                    .join("binaries")
                    .join("codesys-assistant-x86_64-pc-windows-msvc.exe")
            } else {
                // 生产模式（打包后）：Tauri 会将 externalBin 中的文件去掉平台后缀，放在资源根目录
                let resource_dir = app_handle
                    .path()
                    .resource_dir()
                    .expect("无法获取资源目录");
                resource_dir.join("codesys-assistant.exe") // 注意：不带后缀
            };

            // 2. 获取 exe 所在的目录（用于设置工作目录）
            let exe_dir = backend_exe
                .parent()
                .expect("无法获取 exe 所在目录");

            // 3. 启动 Python 后端，指定工作目录，并隐藏终端窗口
            match Command::new(&backend_exe)
                .current_dir(exe_dir)
                .creation_flags(0x08000000) // ⬅️ 新增：CREATE_NO_WINDOW，隐藏终端
                .spawn()
            {
                Ok(_child) => println!("✅ Python 后端已启动: {:?}", backend_exe),
                Err(e) => eprintln!("❌ 启动 Python 后端失败: {:?}，错误: {}", backend_exe, e),
            }

            Ok(())
        })
        .run(tauri::generate_context!())
        .expect("运行 Tauri 应用失败");
}