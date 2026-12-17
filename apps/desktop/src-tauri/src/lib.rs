//! Tauri shell for the desktop rendering agent.

use tauri_plugin_dialog::DialogExt;

#[tauri::command]
async fn pick_folder(app: tauri::AppHandle) -> Result<Option<String>, String> {
    let (sender, receiver) = tokio::sync::oneshot::channel();

    app.dialog().file().pick_folder(move |folder| {
        let _ = sender.send(folder);
    });

    match receiver.await {
        Ok(Some(path)) => {
            let resolved = path.into_path().map_err(|error| error.to_string())?;
            Ok(Some(resolved.to_string_lossy().into_owned()))
        }
        Ok(None) => Ok(None),
        Err(_) => Err("Dialog folder ditutup sebelum folder dipilih.".to_string()),
    }
}

#[tauri::command]
fn create_dir(path: String) -> Result<(), String> {
    std::fs::create_dir_all(&path).map_err(|e| e.to_string())
}

#[tauri::command]
fn write_file(path: String, contents: Vec<u8>) -> Result<(), String> {
    if let Some(parent) = std::path::Path::new(&path).parent() {
        std::fs::create_dir_all(parent).map_err(|e| e.to_string())?;
    }
    std::fs::write(&path, contents).map_err(|e| e.to_string())
}

#[tauri::command]
fn run_ffmpeg(app: tauri::AppHandle, command_id: String, ffmpeg: String, args: Vec<String>, total_duration: f64) -> Result<String, String> {
    use std::io::{BufRead, BufReader};
    use std::process::{Command, Stdio};

    let mut child = Command::new(&ffmpeg)
        .args(&args)
        .stdout(Stdio::null())
        .stderr(Stdio::piped())
        .spawn()
        .map_err(|error| error.to_string())?;

    let stderr = child.stderr.take().ok_or_else(|| "stderr tidak tersedia".to_string())?;
    let reader = BufReader::new(stderr);
    let mut lines: Vec<String> = Vec::new();
    let mut progress = 0.0f64;

    for line in reader.lines() {
        let line = line.map_err(|error| error.to_string())?;
        lines.push(line.clone());
        if let Some(index) = line.find("time=") {
            let rest = &line[index + 5..];
            let token: String = rest.chars().take_while(|character| !character.is_whitespace()).collect();
            let parts: Vec<&str> = token.split(':').collect();
            if parts.len() == 3 {
                if let (Ok(hours), Ok(minutes), Ok(seconds)) =
                    (parts[0].parse::<f64>(), parts[1].parse::<f64>(), parts[2].parse::<f64>())
                {
                    let current = hours * 3600.0 + minutes * 60.0 + seconds;
                    if total_duration > 0.0 {
                        progress = (current / total_duration * 100.0).min(99.0);
                    }
                    let _ = app.emit(
                        "ffmpeg-progress",
                        serde_json::json!({ "commandId": command_id, "progress": progress, "line": line }),
                    );
                }
            }
        }
    }

    let status = child.wait().map_err(|error| error.to_string())?;
    if !status.success() {
        let tail: String = lines
            .iter()
            .rev()
            .take(20)
            .cloned()
            .collect::<Vec<_>>()
            .join("\n");
        return Err(if tail.trim().is_empty() {
            "FFmpeg gagal.".to_string()
        } else {
            tail
        });
    }

    let _ = app.emit(
        "ffmpeg-progress",
        serde_json::json!({ "commandId": command_id, "progress": 100.0, "line": "" }),
    );
    Ok("ok".to_string())
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .plugin(tauri_plugin_dialog::init())
                    .invoke_handler(tauri::generate_handler![pick_folder, create_dir, write_file, run_ffmpeg])
        .run(tauri::generate_context!())
        .expect("Gagal menjalankan ULTIMATE AUTO VIDEO STUDIO");
}
