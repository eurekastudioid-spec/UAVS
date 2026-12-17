"""Signed OAuth state tokens for the YouTube channel connection flow."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from typing import Any


class OAuthStateError(Exception):
    """The OAuth state is invalid, expired, or has a bad signature."""


def _encode(payload: dict[str, Any]) -> str:
    raw = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _decode(value: str) -> dict[str, Any]:
    padding = "=" * (-len(value) % 4)
    try:
        raw = base64.urlsafe_b64decode(value + padding)
        data = json.loads(raw.decode("utf-8"))
    except (ValueError, json.JSONDecodeError) as exc:
        raise OAuthStateError("State OAuth tidak dapat dibaca.") from exc
    if not isinstance(data, dict):
        raise OAuthStateError("State OAuth tidak valid.")
    return data


def _sign(payload: str, secret: str) -> str:
    return hmac.new(secret.encode("utf-8"), payload.encode("ascii"), hashlib.sha256).hexdigest()


def make_oauth_state(
    organization_id: str,
    secret: str,
    *,
    now: float | None = None,
    ttl_seconds: int = 600,
) -> str:
    current = int(time.time() if now is None else now)
    payload = _encode({"orgId": organization_id, "exp": current + ttl_seconds})
    return f"{payload}.{_sign(payload, secret)}"


def parse_oauth_state(
    state: str,
    secret: str,
    *,
    now: float | None = None,
) -> str:
    if "." not in state:
        raise OAuthStateError("Format state OAuth tidak valid.")
    payload, signature = state.rsplit(".", 1)
    expected = _sign(payload, secret)
    if not hmac.compare_digest(signature, expected):
        raise OAuthStateError("Tanda tangan state OAuth tidak valid.")
    data = _decode(payload)
    expires = data.get("exp")
    organization_id = data.get("orgId")
    if not isinstance(expires, int) or not isinstance(organization_id, str) or not organization_id:
        raise OAuthStateError("Isi state OAuth tidak lengkap.")
    current = int(time.time() if now is None else now)
    if expires < current:
        raise OAuthStateError("State OAuth sudah kedaluwarsa. Ulangi hubungkan channel.")
    return organization_id
