use tauri::api::process::{Command, CommandEvent};
use tauri::Manager;
use std::process::Stdio;

fn main() {
    tauri::Builder::default()
        .setup(|app| {
            let app_handle = app.handle();
            let resource_path = app_handle
                .path_resolver()
                .resource_dir()
                .expect("无法获取资源目录");
            
            // 启动 Python 后端（边车模式）
            let (mut rx, _child) = Command::new_sidecar("codesys-assistant")
                .expect("找不到边车程序")
                .spawn()
                .expect("启动边车失败");
            
            // 可选：监听子进程输出日志
            tauri::async_runtime::spawn(async move {
                while let Some(event) = rx.recv().await {
                    if let CommandEvent::Stdout(line) = event {
                        println!("后端输出: {}", line);
                    }
                }
            });
            
            Ok(())
        })
        .run(tauri::generate_context!())
        .expect("运行 Tauri 应用失败");
}