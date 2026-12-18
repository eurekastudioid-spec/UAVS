"""Render Queue service (PHASE 4)."""

from __future__ import annotations

import contextlib
import json
import logging
import re
import shutil
import subprocess
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from engine.visual import build_visual_chain, build_visualizer_source, visualizer_y
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.db.session import SessionLocal
from app.models.identity import AuditLog, Organization
from app.models.projects import Asset, Project
from app.models.render import RenderJob, RenderLog
from app.models.timeline import TimelineClip, TimelineTrack
from app.schemas.render import RenderJobCreate
from app.services import audio as audio_service
from app.services import projects as project_service
from app.services import render_queue
from app.services import visual as visual_service

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
GAP_EPSILON = 0.001
CANCELLED: set[str] = set()
_PROCESSES: dict[str, subprocess.Popen[str]] = {}
_LOCK = threading.Lock()


class RenderServiceError(Exception):
    """Raised for invalid render operations."""


class RenderJobNotFoundError(Exception):
    """The render job does not exist."""


class FFprobeNotFoundError(RenderServiceError):
    """Raised when no usable FFprobe binary can be found."""


class RenderOutputValidationError(RenderServiceError):
    """Raised when an uploaded render output fails FFprobe validation."""


def resolve_ffprobe(settings: Settings) -> str:
    override = settings.ffprobe_path
    if override:
        candidate = Path(override).expanduser()
        if candidate.is_file():
            return str(candidate)
        found = shutil.which(override)
        if found:
            return found
        raise FFprobeNotFoundError(f"FFprobe tidak ditemukan: {override}")
    ffmpeg = settings.ffmpeg_path
    if ffmpeg:
        candidate = Path(ffmpeg).expanduser()
        name = "ffprobe.exe" if candidate.suffix.lower() == ".exe" else "ffprobe"
        sibling = candidate.with_name(name)
        if sibling.is_file():
            return str(sibling)
    found = shutil.which("ffprobe")
    if found:
        return found
    raise FFprobeNotFoundError("FFprobe tidak tersedia; file output tidak dapat divalidasi.")


def validate_render_output(path: Path, settings: Settings) -> dict[str, Any]:
    """Validate a render output file with FFprobe and return basic media info."""
    ffprobe = resolve_ffprobe(settings)
    try:
        result = subprocess.run(
            [
                ffprobe,
                "-v",
                "error",
                "-print_format",
                "json",
                "-show_format",
                "-show_streams",
                str(path),
            ],
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise RenderOutputValidationError(f"FFprobe gagal dijalankan: {exc}") from exc
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "").strip().splitlines()
        message = detail[-1] if detail else "FFprobe menolak file."
        raise RenderOutputValidationError(f"File output bukan video yang valid: {message}")
    try:
        data = json.loads(result.stdout or "{}")
    except json.JSONDecodeError as exc:
        raise RenderOutputValidationError("Keluaran FFprobe tidak dapat dibaca.") from exc
    streams = data.get("streams") or []
    video = next((item for item in streams if item.get("codec_type") == "video"), None)
    if video is None:
        raise RenderOutputValidationError("File output tidak memiliki stream video.")
    raw_duration = (data.get("format") or {}).get("duration") or video.get("duration")
    try:
        duration = float(raw_duration)
    except (TypeError, ValueError) as exc:
        raise RenderOutputValidationError("Durasi video output tidak dapat dibaca.") from exc
    if duration <= 0:
        raise RenderOutputValidationError("Durasi video output tidak valid.")
    return {
        "duration": duration,
        "videoCodec": video.get("codec_name"),
        "width": video.get("width"),
        "height": video.get("height"),
    }


logger = logging.getLogger(__name__)


def cleanup_stale_upload_parts(settings: Settings) -> int:
    """Remove leftover .part upload files under the render output folder."""
    root = settings.render_output_dir
    if not root.exists():
        return 0
    removed = 0
    for path in root.rglob("*.part"):
        if not path.is_file():
            continue
        try:
            path.unlink()
            removed += 1
        except FileNotFoundError:
            continue
        except OSError as exc:
            logger.warning("Gagal menghapus file upload sisa %s: %s", path, exc)
    return removed


def _audit(db: Session, organization: Organization, action: str, entity_type: str, entity_id: str, details: dict | None = None) -> None:
    db.add(AuditLog(organization_id=organization.id, action=action, entity_type=entity_type, entity_id=entity_id, details=details or {}))


def _load_project(db: Session, organization: Organization, project_id: str) -> Project:
    try:
        return project_service.get_project(db, organization, project_id)
    except project_service.ProjectNotFoundError as exc:
        raise RenderServiceError("Proyek tidak ditemukan.") from exc


def _asset_path(asset: Asset) -> Path:
    return audio_service._asset_source_path(asset)


def _visual_for(start: float, visual_clips: list[TimelineClip]) -> TimelineClip | None:
    if not visual_clips:
        return None
    active = [
        clip
        for clip in visual_clips
        if clip.start_seconds - GAP_EPSILON
        <= start
        < clip.start_seconds + clip.duration_seconds + GAP_EPSILON
    ]
    if active:
        return max(active, key=lambda clip: clip.start_seconds)
    earlier = [clip for clip in visual_clips if clip.start_seconds <= start + GAP_EPSILON]
    if earlier:
        return max(earlier, key=lambda clip: clip.start_seconds)
    return visual_clips[0]


def _segments(db: Session, project: Project) -> list[dict[str, Any]]:
    tracks = list(db.scalars(select(TimelineTrack).where(TimelineTrack.project_id == project.id)).all())
    audio_track = next((track for track in tracks if track.kind == "audio"), None)
    visual_track = next((track for track in tracks if track.kind == "visual"), None)
    if audio_track is None:
        return []
    audio_clips = sorted(
        db.scalars(select(TimelineClip).where(TimelineClip.track_id == audio_track.id)).all(),
        key=lambda item: (item.start_seconds, item.position),
    )
    visual_clips: list[TimelineClip] = []
    if visual_track is not None:
        visual_clips = sorted(
            db.scalars(select(TimelineClip).where(TimelineClip.track_id == visual_track.id)).all(),
            key=lambda item: (item.start_seconds, item.position),
        )
    segments: list[dict[str, Any]] = []
    cursor = 0.0
    for audio_clip in audio_clips:
        if audio_clip.asset_id is None:
            continue
        audio_asset = db.get(Asset, audio_clip.asset_id)
        if audio_asset is None:
            continue
        duration = float(audio_clip.duration_seconds or 0.0)
        if duration <= 0:
            continue
        start = float(audio_clip.start_seconds or 0.0)
        visual_clip = _visual_for(start, visual_clips)
        visual_path = None
        visual_in_point = 0.0
        if visual_clip is not None and visual_clip.asset_id:
            visual_asset = db.get(Asset, visual_clip.asset_id)
            if visual_asset is not None:
                visual_path = _asset_path(visual_asset)
                visual_in_point = float(visual_clip.in_point_seconds or 0.0) + max(
                    0.0, start - float(visual_clip.start_seconds or 0.0)
                )
        segments.append(
            {
                "audio_asset_id": audio_asset.id,
                "audio_path": _asset_path(audio_asset),
                "audio_in_point": float(audio_clip.in_point_seconds or 0.0),
                "visual_asset_id": visual_asset.id if visual_asset is not None else None,
                "visual_path": visual_path,
                "visual_in_point": visual_in_point,
                "duration": duration,
                "gap_before": max(0.0, start - cursor),
                "start": start,
                "label": audio_clip.label,
            }
        )
        cursor = max(cursor, start + duration)
    return segments


def detect_video_encoder(ffmpeg: str) -> str:
    result = subprocess.run([ffmpeg, "-encoders"], capture_output=True, text=True, check=False)
    output = (result.stdout or "") + (result.stderr or "")
    candidates = ("h264_nvenc", "h264_qsv", "h264_amf", "libx264")
    for candidate in candidates:
        if candidate not in output:
            continue
        probe = subprocess.run(
            [
                ffmpeg,
                "-hide_banner",
                "-loglevel",
                "error",
                "-f",
                "lavfi",
                "-i",
                "color=c=black:s=64x64:d=0.1:r=30",
                "-frames:v",
                "1",
                "-c:v",
                candidate,
                "-f",
                "null",
                "-",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        if probe.returncode == 0:
            return candidate
    return "libx264"


def build_command(
    segments: list[dict[str, Any]],
    output_path: Path,
    settings_payload: dict[str, Any],
    ffmpeg: str,
    encoder: str,
    visual_settings: dict[str, Any] | None = None,
) -> list[str]:
    if not segments:
        raise RenderServiceError("Timeline kosong; tidak ada yang dirender.")
    visual = visual_settings or {}
    width = int(settings_payload.get("width", 1920))
    height = int(settings_payload.get("height", 1080))

    loop_videos = bool(visual.get("loopVideos", False))
    args: list[str] = [ffmpeg, "-y", "-hide_banner", "-loglevel", "info"]
    visual_slots: list[tuple[int, bool, float]] = []
    audio_slots: list[tuple[int, bool, float]] = []
    input_index = 0
    for segment in segments:
        visual_path = segment["visual_path"]
        duration = float(segment["duration"])
        gap = float(segment.get("gap_before", 0.0))
        if visual_path is None:
            raise RenderServiceError("Setiap segmen membutuhkan visual.")
        if gap > GAP_EPSILON:
            args += [
                "-f",
                "lavfi",
                "-t",
                f"{gap:.3f}",
                "-i",
                f"color=c=black:s={width}x{height}:r=30",
            ]
            visual_slots.append((input_index, True, gap))
            input_index += 1
        if visual_path.suffix.lower() in IMAGE_EXTENSIONS:
            args += ["-loop", "1", "-t", f"{duration:.3f}", "-i", str(visual_path)]
        else:
            if loop_videos:
                args += ["-stream_loop", "-1"]
            in_point = float(segment.get("visual_in_point", 0.0))
            if in_point > 0:
                args += ["-ss", f"{in_point:.3f}"]
            args += ["-t", f"{duration:.3f}", "-i", str(visual_path)]
        visual_slots.append((input_index, False, duration))
        input_index += 1

    for segment in segments:
        duration = float(segment["duration"])
        gap = float(segment.get("gap_before", 0.0))
        in_point = float(segment.get("audio_in_point", 0.0))
        if gap > GAP_EPSILON:
            args += ["-f", "lavfi", "-t", f"{gap:.3f}", "-i", "anullsrc=r=44100:cl=stereo"]
            audio_slots.append((input_index, True, gap))
            input_index += 1
        if in_point > 0:
            args += ["-ss", f"{in_point:.3f}"]
        args += ["-t", f"{duration:.3f}", "-i", str(segment["audio_path"])]
        audio_slots.append((input_index, False, duration))
        input_index += 1

    count = len(visual_slots)
    filters: list[str] = []
    for index, (video_index, is_gap, duration) in enumerate(visual_slots):
        chain = (
            "setsar=1,fps=30,format=yuv420p"
            if is_gap
            else build_visual_chain(visual, width, height, duration)
        )
        filters.append(f"[{video_index}:v]{chain}[v{index}]")
    for index, (audio_index, _is_gap, duration) in enumerate(audio_slots):
        filters.append(
            f"[{audio_index}:a]atrim=start=0:end={duration:.3f},asetpts=PTS-STARTPTS,"
            f"aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo[a{index}]"
        )
    concat_inputs = "".join(f"[v{index}][a{index}]" for index in range(count))
    filters.append(f"{concat_inputs}concat=n={count}:v=1:a=1[v][a]")

    visualizer = str(visual.get("visualizer", "off"))
    if visualizer not in {"", "off"}:
        filters.append("[a]asplit=2[aout][aviz]")
        viz_chain, viz_height = build_visualizer_source(
            visualizer,
            str(visual.get("visualizerColor", "#38bdf8")),
            float(visual.get("visualizerOpacity", 0.7)),
            width,
            height,
        )
        y = visualizer_y(str(visual.get("visualizerPosition", "bottom")), height, viz_height)
        filters.append(f"[aviz]{viz_chain}[viz]")
        filters.append(f"[v][viz]overlay=x=0:y={y}:eof_action=pass[vout]")
        video_map = "[vout]"
        audio_map = "[aout]"
    else:
        video_map = "[v]"
        audio_map = "[a]"
    filter_complex = ";".join(filters)

    args += [
        "-filter_complex",
        filter_complex,
        "-map",
        video_map,
        "-map",
        audio_map,
        "-c:v",
        encoder,
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-shortest",
        str(output_path),
    ]
    return args


def _update_job(job_id: str, session_factory=SessionLocal, **fields: Any) -> None:
    with session_factory() as db:
        job = db.get(RenderJob, job_id)
        if job is None:
            return
        for key, value in fields.items():
            setattr(job, key, value)
        db.commit()


def _add_log(job_id: str, level: str, message: str, session_factory=SessionLocal) -> None:
    with session_factory() as db:
        db.add(RenderLog(job_id=job_id, level=level, message=message))
        db.commit()


def process_render_job(job_id: str, settings: Settings, session_factory=SessionLocal) -> None:
    with session_factory() as db:
        job = db.get(RenderJob, job_id)
        if job is None:
            return
        project = db.get(Project, job.project_id)
        segments = _segments(db, project) if project is not None else []
        visual_settings = visual_service.get_visual_settings(db, project).model_dump() if project is not None else {}
        job_settings = dict(job.settings or {})
        job.status = "running"
        job.started_at = datetime.now(UTC)
        job.attempts += 1
        db.commit()

    if not segments:
        _update_job(job_id, session_factory=session_factory, status="failed", error="Timeline kosong; tidak ada yang dirender.", completed_at=datetime.now(UTC))
        _add_log(job_id, "error", "Timeline kosong.", session_factory=session_factory)
        return

    ffmpeg = settings.ffmpeg_path or "ffmpeg"
    try:
        from engine.audio.ffmpeg import resolve_ffmpeg

        ffmpeg = resolve_ffmpeg(settings.ffmpeg_path)
    except Exception:
        pass

    output_dir = settings.render_output_dir / (project.id if project else "unknown") / job_id
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / f"{job_id}.mp4"
    encoder = detect_video_encoder(ffmpeg)
    try:
        command = build_command(segments, output_path, job_settings, ffmpeg, encoder, visual_settings)
    except RenderServiceError as exc:
        _update_job(job_id, session_factory=session_factory, status="failed", error=str(exc), completed_at=datetime.now(UTC))
        _add_log(job_id, "error", str(exc), session_factory=session_factory)
        return

    total_duration = sum(segment["duration"] for segment in segments)
    _add_log(job_id, "info", f"Mulai render dengan encoder {encoder}.", session_factory=session_factory)
    _update_job(job_id, session_factory=session_factory, output_path=str(output_path))

    proc = subprocess.Popen(
        command,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        text=True,
    )
    with _LOCK:
        _PROCESSES[job_id] = proc

    cancelled = False
    stderr_lines: list[str] = []
    time_pattern = re.compile(r"time=(\d+):(\d+):(\d+(?:\.\d+)?)")
    line_count = 0
    assert proc.stderr is not None
    for line in proc.stderr:
        if job_id in CANCELLED:
            cancelled = True
            proc.terminate()
            break
        stderr_lines.append(line)
        match = time_pattern.search(line)
        if match and total_duration > 0:
            hours, minutes, seconds = match.groups()
            current = int(hours) * 3600 + int(minutes) * 60 + float(seconds)
            progress = min(99.0, (current / total_duration) * 100.0)
            line_count += 1
            if line_count % 5 == 0:
                _update_job(job_id, session_factory=session_factory, progress=progress)
    proc.wait()
    with _LOCK:
        _PROCESSES.pop(job_id, None)

    if job_id in CANCELLED or cancelled:
        CANCELLED.discard(job_id)
        _update_job(job_id, session_factory=session_factory, status="cancelled", progress=0.0, completed_at=datetime.now(UTC))
        _add_log(job_id, "info", "Render dibatalkan.", session_factory=session_factory)
        with _LOCK:
            if output_path.exists():
                output_path.unlink(missing_ok=True)
        return

    if proc.returncode != 0:
        tail = "".join(stderr_lines[-20:]).strip() or "FFmpeg gagal."
        _update_job(job_id, session_factory=session_factory, status="failed", error=tail, completed_at=datetime.now(UTC))
        _add_log(job_id, "error", tail, session_factory=session_factory)
        return

    if not output_path.is_file() or output_path.stat().st_size <= 0:
        _update_job(job_id, session_factory=session_factory, status="failed", error="File output tidak valid.", completed_at=datetime.now(UTC))
        _add_log(job_id, "error", "File output tidak valid.", session_factory=session_factory)
        return

    _update_job(job_id, session_factory=session_factory, status="completed", progress=100.0, completed_at=datetime.now(UTC))
    _add_log(job_id, "info", "Render selesai.", session_factory=session_factory)


def create_render_job(db: Session, organization: Organization, project: Project, payload: RenderJobCreate, settings: Settings) -> RenderJob:
    segments = _segments(db, project)
    if not segments:
        raise RenderServiceError("Timeline kosong; buat timeline terlebih dahulu.")
    mode = payload.mode or "L4"
    settings_payload = dict(payload.settings or {})
    if payload.name:
        settings_payload["name"] = payload.name

    device_id = getattr(payload, "deviceId", None)
    device = None
    if device_id is not None:
        from app.models.identity import Device

        device = db.get(Device, device_id)
        if device is None or device.organization_id != organization.id:
            raise RenderServiceError("Perangkat tidak ditemukan.")
        if device.status == "revoked":
            raise RenderServiceError("Perangkat sudah dicabut.")

    job = RenderJob(
        organization_id=organization.id,
        project_id=project.id,
        device_id=device.id if device is not None else None,
        mode=mode,
        status="queued",
        settings=settings_payload,
    )
    db.add(job)
    db.flush()
    _audit(db, organization, "render.job.created", "render_job", job.id, {"mode": mode})

    if device is not None:
        from app.models.identity import DeviceCommand

        command = DeviceCommand(
            device_id=device.id,
            organization_id=organization.id,
            command_type="render",
            payload={"jobId": job.id, "projectId": project.id, "mode": mode},
            status="pending",
        )
        db.add(command)

    db.commit()
    db.refresh(job)

    if device is None:
        render_queue.enqueue(job.id)
    return job


def dispatch_render_job(
    db: Session, organization: Organization, project: Project, job_id: str, device_id: str
) -> RenderJob:
    job = get_render_job(db, project, job_id)
    if job.status not in {"queued", "failed", "cancelled"}:
        raise RenderServiceError("Render job tidak dapat dikirim ke perangkat pada status ini.")
    from app.models.identity import Device, DeviceCommand

    device = db.get(Device, device_id)
    if device is None or device.organization_id != organization.id:
        raise RenderServiceError("Perangkat tidak ditemukan.")
    if device.status == "revoked":
        raise RenderServiceError("Perangkat sudah dicabut.")

    job.device_id = device.id
    job.status = "queued"
    job.error = None
    job.completed_at = None
    db.flush()
    command = DeviceCommand(
        device_id=device.id,
        organization_id=organization.id,
        command_type="render",
        payload={"jobId": job.id, "projectId": project.id, "mode": job.mode},
        status="pending",
    )
    db.add(command)
    _audit(db, organization, "render.job.dispatched", "render_job", job.id, {"deviceId": device.id})
    db.commit()
    db.refresh(job)
    return job


def get_render_spec(
    db: Session,
    organization: Organization,
    project: Project,
    job_id: str,
    settings: Settings,
) -> dict[str, Any]:
    job = get_render_job(db, project, job_id)
    segments = _segments(db, project)
    if not segments:
        raise RenderServiceError("Timeline kosong; tidak ada yang dirender.")
    visual_settings = visual_service.get_visual_settings(db, project).model_dump()
    job_settings = dict(job.settings or {})
    ffmpeg = settings.ffmpeg_path or "ffmpeg"
    try:
        from engine.audio.ffmpeg import resolve_ffmpeg

        ffmpeg = resolve_ffmpeg(settings.ffmpeg_path)
    except Exception:
        pass
    output_dir = settings.render_output_dir / project.id / job.id
    output_dir.mkdir(parents=True, exist_ok=True)
    output_path = output_dir / f"{job.id}.mp4"
    encoder = detect_video_encoder(ffmpeg)
    command = build_command(segments, output_path, job_settings, ffmpeg, encoder, visual_settings)
    total_duration = sum(float(segment["duration"]) for segment in segments)
    # Collect unique assets so the desktop agent can download them locally.
    asset_map: dict[str, str] = {}
    for segment in segments:
        for key in ("audio_asset_id", "visual_asset_id"):
            asset_id = segment.get(key)
            if not isinstance(asset_id, str) or asset_id in asset_map:
                continue
            asset = db.get(Asset, asset_id)
            if asset is None:
                continue
            try:
                asset_map[asset_id] = str(_asset_path(asset))
            except Exception:
                continue
    assets = [{"assetId": aid, "serverPath": path} for aid, path in asset_map.items()]
    return {
        "jobId": job.id,
        "projectId": project.id,
        "ffmpeg": ffmpeg,
        "command": command,
        "totalDuration": total_duration,
        "outputPath": str(output_path),
        "encoder": encoder,
        "maxOutputBytes": settings.render_output_max_bytes,
        "assets": assets,
    }


def list_render_jobs(db: Session, project: Project) -> list[RenderJob]:
    return list(db.scalars(select(RenderJob).where(RenderJob.project_id == project.id).order_by(RenderJob.created_at.desc())).all())


def get_render_job(db: Session, project: Project, job_id: str) -> RenderJob:
    job = db.get(RenderJob, job_id)
    if job is None or job.project_id != project.id:
        raise RenderJobNotFoundError(job_id)
    return job


def cancel_render_job(db: Session, project: Project, job_id: str) -> RenderJob:
    job = get_render_job(db, project, job_id)
    if job.status in {"completed", "failed", "cancelled"}:
        return job
    CANCELLED.add(job_id)
    with _LOCK:
        proc = _PROCESSES.get(job_id)
    if proc is not None:
        with contextlib.suppress(Exception):
            proc.terminate()
    job.status = "cancelled"
    job.completed_at = datetime.now(UTC)
    db.commit()
    db.refresh(job)
    _add_log(job_id, "info", "Render dibatalkan oleh pengguna.")
    return job
