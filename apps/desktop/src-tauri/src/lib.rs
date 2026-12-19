//! Tauri shell for the desktop rendering agent.

use futures_util::StreamExt;
use tauri::Emitter;
use tauri_plugin_dialog::DialogExt;
use tokio::io::AsyncWriteExt;
use tokio_util::io::ReaderStream;

#[allow(deprecated)]
fn ensure_crypto_provider() {
    static ONCE: std::sync::Once = std::sync::Once::new();
    ONCE.call_once(|| {
        let _ = rustls::crypto::ring::default_provider().install_default();
    });
}

#[derive(serde::Serialize)]
struct UploadResult {
    status: u16,
    body: String,
}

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
async fn upload_file(
    url: String,
    token: String,
    path: String,
    max_bytes: Option<u64>,
) -> Result<UploadResult, String> {
    ensure_crypto_provider();
    let metadata = tokio::fs::metadata(&path)
        .await
        .map_err(|e| e.to_string())?;
    let size = metadata.len();
    if let Some(limit) = max_bytes {
        if size > limit {
            return Err(format!("File melebihi batas {limit} byte."));
        }
    }
    let file = tokio::fs::File::open(&path)
        .await
        .map_err(|e| e.to_string())?;
    let body = reqwest::Body::wrap_stream(ReaderStream::new(file));
    let response = reqwest::Client::new()
        .post(&url)
        .header("X-Device-Token", token)
        .header("Content-Type", "application/octet-stream")
        .header("Content-Length", size)
        .body(body)
        .send()
        .await
        .map_err(|e| e.to_string())?;
    let status = response.status().as_u16();
    let body = response.text().await.unwrap_or_default();
    Ok(UploadResult { status, body })
}

#[tauri::command]
async fn download_file(
    url: String,
    token: String,
    path: String,
    max_bytes: Option<u64>,
) -> Result<u64, String> {
    ensure_crypto_provider();
    let response = reqwest::Client::new()
        .get(&url)
        .header("X-Device-Token", token)
        .send()
        .await
        .map_err(|e| format!("Unduhan gagal: {e}"))?;
    let status = response.status();
    if !status.is_success() {
        return Err(format!("Unduhan gagal: HTTP {}", status.as_u16()));
    }
    if let (Some(limit), Some(length)) = (max_bytes, response.content_length()) {
        if length > limit {
            return Err(format!("File melebihi batas {limit} byte."));
        }
    }
    let result: Result<u64, String> = async {
        if let Some(parent) = std::path::Path::new(&path).parent() {
            tokio::fs::create_dir_all(parent)
                .await
                .map_err(|e| e.to_string())?;
        }
        let mut file = tokio::fs::File::create(&path)
            .await
            .map_err(|e| e.to_string())?;
        let mut total: u64 = 0;
        let mut stream = response.bytes_stream();
        while let Some(chunk) = stream.next().await {
            let chunk = chunk.map_err(|e| format!("Unduhan gagal: {e}"))?;
            total += chunk.len() as u64;
            if let Some(limit) = max_bytes {
                if total > limit {
                    return Err(format!("File melebihi batas {limit} byte."));
                }
            }
            file.write_all(&chunk).await.map_err(|e| e.to_string())?;
        }
        file.flush().await.map_err(|e| e.to_string())?;
        Ok(total)
    }
    .await;
    if result.is_err() {
        let _ = tokio::fs::remove_file(&path).await;
    }
    result
}

fn resolve_ffmpeg_path(configured: &str) -> String {
    if !configured.is_empty() && configured != "ffmpeg" {
        return configured.to_string();
    }

    for name in ["SATSET_FFMPEG", "FFMPEG_PATH"] {
        if let Ok(value) = std::env::var(name) {
            if !value.is_empty() {
                return value;
            }
        }
    }

    let exe_name = if cfg!(target_os = "windows") {
        "ffmpeg.exe"
    } else {
        "ffmpeg"
    };
    let separator = if cfg!(target_os = "windows") {
        ';'
    } else {
        ':'
    };
    if let Ok(path_var) = std::env::var("PATH") {
        for dir in path_var.split(separator) {
            let candidate = std::path::Path::new(dir).join(exe_name);
            if candidate.is_file() {
                return candidate.to_string_lossy().to_string();
            }
        }
    }

    if cfg!(target_os = "windows") {
        for dir in ["C:\\ffmpeg\\bin", "C:\\Program Files\\ffmpeg\\bin"] {
            let candidate = std::path::Path::new(dir).join("ffmpeg.exe");
            if candidate.is_file() {
                return candidate.to_string_lossy().to_string();
            }
        }
    }

    "ffmpeg".to_string()
}

#[tauri::command]
fn run_ffmpeg(
    app: tauri::AppHandle,
    command_id: String,
    ffmpeg: String,
    args: Vec<String>,
    total_duration: f64,
    stall_timeout_seconds: Option<f64>,
) -> Result<String, String> {
    use std::io::{BufRead, BufReader};
    use std::process::{Command, Stdio};
    use std::sync::mpsc;
    use std::time::{Duration, Instant};

    let stall_seconds = stall_timeout_seconds.unwrap_or(120.0);
    let stall_limit = if stall_seconds > 0.0 {
        Some(Duration::from_secs_f64(stall_seconds.max(0.1)))
    } else {
        None
    };

    let ffmpeg = resolve_ffmpeg_path(&ffmpeg);
    let mut child = Command::new(&ffmpeg)
        .args(&args)
        .stdout(Stdio::null())
        .stderr(Stdio::piped())
        .spawn()
        .map_err(|error| error.to_string())?;

    let stderr = child
        .stderr
        .take()
        .ok_or_else(|| "stderr tidak tersedia".to_string())?;
    let (sender, receiver) = mpsc::channel::<Result<String, String>>();
    std::thread::spawn(move || {
        let reader = BufReader::new(stderr);
        for line in reader.lines() {
            let message = line.map_err(|error| error.to_string());
            if sender.send(message).is_err() {
                break;
            }
        }
    });

    let mut lines: Vec<String> = Vec::new();
    let mut progress = 0.0f64;
    let mut last_activity = Instant::now();

    loop {
        let message = match stall_limit {
            Some(limit) => {
                let remaining = limit.saturating_sub(last_activity.elapsed());
                match receiver.recv_timeout(remaining) {
                    Ok(message) => message,
                    Err(mpsc::RecvTimeoutError::Timeout) => {
                        let _ = child.kill();
                        let _ = child.wait();
                        return Err(format!(
                            "FFmpeg macet: tidak ada kemajuan selama {:.0} detik; proses dihentikan.",
                            stall_seconds
                        ));
                    }
                    Err(mpsc::RecvTimeoutError::Disconnected) => break,
                }
            }
            None => match receiver.recv() {
                Ok(message) => message,
                Err(_) => break,
            },
        };
        let line = match message {
            Ok(line) => line,
            Err(error) => {
                let _ = child.kill();
                let _ = child.wait();
                return Err(error);
            }
        };
        // Any output counts as activity, so a noisy but live FFmpeg does not
        // trip the stall watchdog; only true silence does.
        last_activity = Instant::now();
        if lines.len() >= 20 {
            lines.remove(0);
        }
        lines.push(line.clone());
        if let Some(index) = line.find("time=") {
            let rest = &line[index + 5..];
            let token: String = rest
                .chars()
                .take_while(|character| !character.is_whitespace())
                .collect();
            let parts: Vec<&str> = token.split(':').collect();
            if parts.len() == 3 {
                if let (Ok(hours), Ok(minutes), Ok(seconds)) = (
                    parts[0].parse::<f64>(),
                    parts[1].parse::<f64>(),
                    parts[2].parse::<f64>(),
                ) {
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
        .invoke_handler(tauri::generate_handler![
            pick_folder,
            create_dir,
            upload_file,
            download_file,
            run_ffmpeg
        ])
        .run(tauri::generate_context!())
        .expect("Gagal menjalankan ULTIMATE AUTO VIDEO STUDIO");
}
