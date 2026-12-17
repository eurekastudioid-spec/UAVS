"""Token encryption and OAuth signing helpers for the YouTube Agent (PHASE 7)."""

from __future__ import annotations

import base64
import hashlib

from cryptography.fernet import Fernet, InvalidToken

from app.core.config import Settings


class YouTubeCryptoError(Exception):
    """Token encryption or decryption failed."""


def _secret(settings: Settings) -> str:
    value = settings.youtube_token_key or settings.google_oauth_client_secret
    if not value:
        raise YouTubeCryptoError(
            "YOUTUBE_TOKEN_KEY atau GOOGLE_OAUTH_CLIENT_SECRET belum diatur."
        )
    return value


def state_secret(settings: Settings) -> str:
    return _secret(settings)


def _fernet(settings: Settings) -> Fernet:
    digest = hashlib.sha256(_secret(settings).encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def encrypt_token(value: str, settings: Settings) -> str:
    try:
        return _fernet(settings).encrypt(value.encode("utf-8")).decode("ascii")
    except YouTubeCryptoError:
        raise
    except Exception as exc:  # pragma: no cover - defensive
        raise YouTubeCryptoError("Token YouTube tidak dapat dienkripsi.") from exc


def decrypt_token(value: str, settings: Settings) -> str:
    try:
        return _fernet(settings).decrypt(value.encode("ascii")).decode("utf-8")
    except YouTubeCryptoError:
        raise
    except (InvalidToken, ValueError) as exc:
        raise YouTubeCryptoError(
            "Token YouTube tidak dapat didekripsi. Periksa YOUTUBE_TOKEN_KEY."
        ) from exc
