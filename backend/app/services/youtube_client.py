"""Minimal YouTube Data API v3 and YouTube Analytics API client (PHASE 7)."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from datetime import date
from pathlib import Path
from typing import Any

import httpx

from app.core.config import Settings

GOOGLE_AUTHORIZE_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
YOUTUBE_API_BASE = "https://www.googleapis.com/youtube/v3"
YOUTUBE_UPLOAD_BASE = "https://www.googleapis.com/upload/youtube/v3"
YOUTUBE_ANALYTICS_BASE = "https://youtubeanalytics.googleapis.com/v2"

YOUTUBE_SCOPES = (
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
    "https://www.googleapis.com/auth/yt-analytics.readonly",
)
UPLOAD_CHUNK_SIZE = 1024 * 1024


class YouTubeAPIError(Exception):
    """A Google or YouTube API request failed."""


def _error_message(response: httpx.Response) -> str:
    try:
        payload = response.json()
    except ValueError:
        payload = None
    if isinstance(payload, dict):
        error = payload.get("error")
        if isinstance(error, dict):
            message = error.get("message")
            if isinstance(message, str) and message:
                return message
        if isinstance(error, str) and error:
            description = payload.get("error_description")
            return f"{error}: {description}" if description else error
    text = response.text.strip()
    return text[:400] if text else f"HTTP {response.status_code}"


def _client(
    transport: httpx.BaseTransport | None = None, timeout: float | httpx.Timeout = 60.0
) -> httpx.Client:
    return httpx.Client(timeout=timeout, transport=transport)


def exchange_code(
    code: str,
    settings: Settings,
    *,
    transport: httpx.BaseTransport | None = None,
) -> dict[str, Any]:
    data = {
        "code": code,
        "client_id": settings.google_oauth_client_id or "",
        "client_secret": settings.google_oauth_client_secret or "",
        "redirect_uri": settings.google_oauth_redirect_uri,
        "grant_type": "authorization_code",
    }
    try:
        with _client(transport) as client:
            response = client.post(GOOGLE_TOKEN_URL, data=data)
    except httpx.HTTPError as exc:
        raise YouTubeAPIError(f"Gagal menghubungi Google OAuth: {exc}") from exc
    if response.status_code >= 400:
        raise YouTubeAPIError(f"Google OAuth menolak kode: {_error_message(response)}")
    payload = response.json()
    if not isinstance(payload, dict) or not payload.get("access_token"):
        raise YouTubeAPIError("Respons Google OAuth tidak berisi access token.")
    return payload


def refresh_access_token(
    refresh_token: str,
    settings: Settings,
    *,
    transport: httpx.BaseTransport | None = None,
) -> dict[str, Any]:
    data = {
        "refresh_token": refresh_token,
        "client_id": settings.google_oauth_client_id or "",
        "client_secret": settings.google_oauth_client_secret or "",
        "grant_type": "refresh_token",
    }
    try:
        with _client(transport) as client:
            response = client.post(GOOGLE_TOKEN_URL, data=data)
    except httpx.HTTPError as exc:
        raise YouTubeAPIError(f"Gagal memperbarui token YouTube: {exc}") from exc
    if response.status_code >= 400:
        raise YouTubeAPIError(f"Token YouTube tidak dapat diperbarui: {_error_message(response)}")
    payload = response.json()
    if not isinstance(payload, dict) or not payload.get("access_token"):
        raise YouTubeAPIError("Respons refresh token tidak berisi access token.")
    return payload


def fetch_channel(
    access_token: str,
    *,
    transport: httpx.BaseTransport | None = None,
) -> dict[str, Any]:
    headers = {"Authorization": f"Bearer {access_token}"}
    params = {"part": "snippet", "mine": "true"}
    try:
        with _client(transport) as client:
            response = client.get(f"{YOUTUBE_API_BASE}/channels", headers=headers, params=params)
    except httpx.HTTPError as exc:
        raise YouTubeAPIError(f"Gagal membaca channel YouTube: {exc}") from exc
    if response.status_code >= 400:
        raise YouTubeAPIError(_error_message(response))
    items = response.json().get("items") or []
    if not items:
        raise YouTubeAPIError("Akun Google ini tidak memiliki channel YouTube.")
    item = items[0]
    snippet = item.get("snippet") or {}
    thumbnails = snippet.get("thumbnails") or {}
    thumbnail = thumbnails.get("default") or thumbnails.get("medium") or {}
    return {
        "id": str(item.get("id") or ""),
        "title": str(snippet.get("title") or "Channel YouTube"),
        "handle": snippet.get("customUrl") or None,
        "thumbnailUrl": thumbnail.get("url") or None,
    }


def upload_video(
    access_token: str,
    file_path: Path,
    metadata: dict[str, Any],
    *,
    progress_callback: Callable[[int, int], None] | None = None,
    transport: httpx.BaseTransport | None = None,
    timeout: float = 60.0,
) -> str:
    if not file_path.is_file():
        raise YouTubeAPIError("File video tidak ditemukan.")
    size = file_path.stat().st_size
    if size <= 0:
        raise YouTubeAPIError("File video kosong.")
    headers = {
        "Authorization": f"Bearer {access_token}",
        "X-Upload-Content-Type": "video/*",
        "X-Upload-Content-Length": str(size),
    }
    params = {"uploadType": "resumable", "part": "snippet,status"}
    try:
        upload_timeout = httpx.Timeout(
            connect=30.0, read=timeout, write=30.0, pool=30.0
        )
        with _client(transport, timeout=upload_timeout) as client:
            init = client.post(
                f"{YOUTUBE_UPLOAD_BASE}/videos",
                headers=headers,
                params=params,
                json=metadata,
            )
            if init.status_code >= 400:
                raise YouTubeAPIError(_error_message(init))
            upload_url = init.headers.get("location")
            if not upload_url:
                raise YouTubeAPIError("YouTube tidak mengembalikan URL upload.")
            sent = 0

            def chunks() -> Iterator[bytes]:
                nonlocal sent
                with file_path.open("rb") as handle:
                    while True:
                        chunk = handle.read(UPLOAD_CHUNK_SIZE)
                        if not chunk:
                            break
                        sent += len(chunk)
                        if progress_callback is not None:
                            progress_callback(sent, size)
                        yield chunk

            upload_headers = {
                "Content-Type": "video/*",
                "Content-Length": str(size),
            }
            response = client.put(upload_url, headers=upload_headers, content=chunks())
    except httpx.HTTPError as exc:
        raise YouTubeAPIError(f"Upload video ke YouTube gagal: {exc}") from exc
    if response.status_code >= 400:
        raise YouTubeAPIError(_error_message(response))
    payload = response.json()
    video_id = payload.get("id") if isinstance(payload, dict) else None
    if not video_id:
        raise YouTubeAPIError("YouTube tidak mengembalikan ID video.")
    return str(video_id)


def fetch_analytics(
    access_token: str,
    *,
    start_date: date,
    end_date: date,
    transport: httpx.BaseTransport | None = None,
) -> list[dict[str, Any]]:
    headers = {"Authorization": f"Bearer {access_token}"}
    params = {
        "ids": "channel==MINE",
        "startDate": start_date.isoformat(),
        "endDate": end_date.isoformat(),
        "metrics": "views,estimatedMinutesWatched,subscribersGained,subscribersLost",
        "dimensions": "day",
        "sort": "day",
    }
    try:
        with _client(transport) as client:
            response = client.get(f"{YOUTUBE_ANALYTICS_BASE}/reports", headers=headers, params=params)
    except httpx.HTTPError as exc:
        raise YouTubeAPIError(f"Gagal membaca analitik YouTube: {exc}") from exc
    if response.status_code >= 400:
        raise YouTubeAPIError(_error_message(response))
    payload = response.json()
    columns = [str(item.get("name")) for item in (payload.get("columnHeaders") or [])]
    rows = payload.get("rows") or []
    result: list[dict[str, Any]] = []
    for row in rows:
        if len(row) != len(columns):
            continue
        raw = dict(zip(columns, row, strict=True))
        row_date = raw.get("day")
        if not isinstance(row_date, str):
            continue
        try:
            parsed_date = date.fromisoformat(row_date)
        except ValueError:
            continue
        result.append(
            {
                "date": parsed_date,
                "views": _int_or_none(raw.get("views")),
                "watchTimeMinutes": _float_or_none(raw.get("estimatedMinutesWatched")),
                "subscribersGained": _int_or_none(raw.get("subscribersGained")),
                "subscribersLost": _int_or_none(raw.get("subscribersLost")),
                "raw": raw,
            }
        )
    return result


def _int_or_none(value: Any) -> int | None:
    if value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _float_or_none(value: Any) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None
