"""Password hashing and signed access tokens (stdlib only)."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time

PBKDF2_ITERATIONS = 390_000
TOKEN_ALGORITHM = "HS256"


class TokenError(Exception):
    """Raised when an access token is malformed, forged, or expired."""


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    derived = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt.hex()}${derived.hex()}"


def verify_password(password: str, stored: str | None) -> bool:
    if not stored:
        return False
    try:
        algorithm, iterations_text, salt_text, hash_text = stored.split("$")
        if algorithm != "pbkdf2_sha256":
            return False
        iterations = int(iterations_text)
        salt = bytes.fromhex(salt_text)
        expected = bytes.fromhex(hash_text)
    except (ValueError, TypeError):
        return False
    derived = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return hmac.compare_digest(derived, expected)


def _b64encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64decode(text: str) -> bytes:
    padding = "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode(text + padding)


def _sign(signing_input: bytes, secret: str) -> bytes:
    return hmac.new(secret.encode("utf-8"), signing_input, hashlib.sha256).digest()


def create_access_token(
    subject: str, secret: str, ttl_hours: int, token_version: int = 0
) -> tuple[str, int]:
    """Return a signed compact token and its lifetime in seconds."""
    now = int(time.time())
    expires_in = max(1, int(ttl_hours * 3600))
    header = {"alg": TOKEN_ALGORITHM, "typ": "JWT"}
    payload = {
        "sub": subject,
        "iat": now,
        "exp": now + expires_in,
        "ver": max(0, int(token_version)),
    }
    header_part = _b64encode(json.dumps(header, separators=(",", ":")).encode("utf-8"))
    payload_part = _b64encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    signing_input = f"{header_part}.{payload_part}".encode("ascii")
    signature = _b64encode(_sign(signing_input, secret))
    return f"{header_part}.{payload_part}.{signature}", expires_in


def decode_access_token(token: str, secret: str) -> dict[str, object]:
    try:
        header_part, payload_part, signature_part = token.split(".")
        signing_input = f"{header_part}.{payload_part}".encode("ascii")
        expected = _sign(signing_input, secret)
        if not hmac.compare_digest(_b64decode(signature_part), expected):
            raise TokenError("Tanda tangan token tidak valid.")
        header = json.loads(_b64decode(header_part))
        payload = json.loads(_b64decode(payload_part))
    except TokenError:
        raise
    except Exception as exc:  # noqa: BLE001 - any decode failure means an invalid token
        raise TokenError("Token tidak valid.") from exc
    if not isinstance(header, dict) or header.get("alg") != TOKEN_ALGORITHM:
        raise TokenError("Algoritma token tidak didukung.")
    if not isinstance(payload, dict):
        raise TokenError("Isi token tidak valid.")
    subject = payload.get("sub")
    expires = payload.get("exp")
    if not isinstance(subject, str) or not subject:
        raise TokenError("Token tidak memiliki subjek.")
    if not isinstance(expires, (int, float)) or expires <= time.time():
        raise TokenError("Token sudah kedaluwarsa.")
    return payload
