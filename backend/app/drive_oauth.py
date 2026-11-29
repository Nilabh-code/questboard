"""Server-only Google Drive OAuth helpers for issue #2.

Everything in this module stays on the server: signed single-use state, code
exchange over HTTPS, token encryption and the private team Drive service.
The browser only ever receives an authorize URL and opaque attachment paths.
No Google SDK credential is imported until a Drive service is actually built.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import time
from datetime import datetime, timezone
from typing import Any
from urllib.parse import parse_qs, urlencode, urlparse

import httpx
import jwt

SCOPE = "https://www.googleapis.com/auth/drive"
AUTHORIZE_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
TOKEN_URI = TOKEN_URL
STATE_TTL_SECONDS = 600
CALLBACK_PATH = "/api/drive/callback"
# The registered route lives under /oauth; both shapes are accepted when
# deriving the app's base path from a configured callback URL.
CALLBACK_ROUTE_PATH = "/api/drive/oauth/callback"
CREATE_TEAM_PATH = "/create-team"
_FOLDER_ID = r"[A-Za-z0-9_-]+"
_DRIVE_FOLDERS_PATH = re.compile(rf"^/drive/(?:u/\d+/)?folders/({_FOLDER_ID})/?$")
_OPEN_PATH = re.compile(rf"^/open/?$")


class OAuthError(RuntimeError):
    """Closed, non-secret failure from the Google OAuth exchange."""


def _b64u(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _unb64u(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def _secret_bytes(secret: str) -> bytes:
    if not isinstance(secret, str) or not secret:
        raise OAuthError("No application signing secret is configured")
    return secret.encode("utf-8")


def _hmac_key(secret: str) -> bytes:
    """Derive a full 32-byte HMAC key, independent of secret length."""
    return hashlib.sha256(_secret_bytes(secret)).digest()


def _timestamp(now: float | None = None) -> float:
    return time.time() if now is None else now


def _iso(when: float) -> str:
    return datetime.fromtimestamp(when, tz=timezone.utc).isoformat()


def timestamp_iso() -> str:
    """Real ISO-8601 UTC value for timestamptz columns (never SQL ``now()``)."""
    return _iso(_timestamp())


def extract_drive_folder_id(value: Any) -> str:
    """Return only the folder id from a raw id or a Drive folder link.

    Anything that is not an unambiguous Drive folder reference is rejected;
    the full URL (including any folder name in a query string) is never stored.
    """
    raw = str(value or "").strip()
    if not raw:
        raise ValueError("Drive folder is required")
    if "://" not in raw:
        if not re.fullmatch(_FOLDER_ID, raw):
            raise ValueError("Invalid Drive folder id")
        return raw
    parsed = urlparse(raw)
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.hostname:
        raise ValueError("Invalid Drive folder link")
    host = (parsed.hostname or "").lower()
    if host not in {"drive.google.com", "www.drive.google.com"}:
        raise ValueError("Only Google Drive folder links are accepted")
    folder = _DRIVE_FOLDERS_PATH.match(parsed.path)
    if folder:
        candidate = folder.group(1)
    elif _OPEN_PATH.match(parsed.path):
        ids = parse_qs(parsed.query).get("id", [])
        candidate = ids[0] if ids else ""
    else:
        raise ValueError("Link is not a Google Drive folder")
    if not re.fullmatch(_FOLDER_ID, candidate):
        raise ValueError("Invalid Drive folder id")
    return candidate


def _sign_payload(payload: dict, secret: str) -> str:
    encoded = _b64u(json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8"))
    signature = _b64u(hmac.new(_hmac_key(secret), encoded.encode("ascii"), hashlib.sha256).digest())
    return f"{encoded}.{signature}"


def issue_state(client: Any, secret: str, team_id: str, user_id: str) -> str:
    """Create an HMAC-signed state bound to one team/user and record its nonce."""
    if not team_id or not user_id:
        raise OAuthError("State requires a team and a user")
    now = _timestamp()
    nonce = secrets.token_urlsafe(24)
    payload = {
        "team_id": team_id,
        "user_id": user_id,
        "nonce": nonce,
        "exp": int(now) + STATE_TTL_SECONDS,
    }
    client.table("oauth_states").insert(
        {
            "nonce": nonce,
            "team_id": team_id,
            "user_id": user_id,
            "expires_at": _iso(payload["exp"]),
            "created_at": _iso(now),
        }
    ).execute()
    return _sign_payload(payload, secret)


def consume_state(client: Any, secret: str, state: str) -> dict | None:
    """Verify and atomically consume state; reject tampering, expiry and replay."""
    if not isinstance(state, str) or state.count(".") != 1:
        return None
    encoded, signature = state.split(".")
    try:
        expected = _b64u(
            hmac.new(_hmac_key(secret), encoded.encode("ascii"), hashlib.sha256).digest()
        )
    except (UnicodeEncodeError, OAuthError):
        return None
    if not hmac.compare_digest(signature, expected):
        return None
    try:
        payload = json.loads(_unb64u(encoded).decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return None
    if not isinstance(payload, dict):
        return None
    exp = payload.get("exp")
    nonce = payload.get("nonce")
    if not isinstance(exp, (int, float)) or not isinstance(nonce, str) or not nonce:
        return None
    now = _timestamp()
    if exp <= now:
        return None

    rows = client.table("oauth_states").select("*").eq("nonce", nonce).execute().get("data") or []
    if not rows:
        return None
    row = rows[0]
    if (
        row.get("team_id") != payload.get("team_id")
        or row.get("user_id") != payload.get("user_id")
        or row.get("used_at")
    ):
        return None
    consumed = (
        client.table("oauth_states")
        .update({"used_at": _iso(now)})
        .eq("nonce", nonce)
        .is_("used_at", "null")
        .execute()
        .get("data")
        or []
    )
    if not consumed:
        return None
    return payload


def encrypt_token(value: str, secret: str) -> str:
    """Fernet-encrypt a refresh token with a key derived from the JWT secret."""
    from cryptography.fernet import Fernet  # lazy: importing the API needs no crypto

    if not value or not isinstance(value, str):
        raise OAuthError("No token to encrypt")
    key = base64.urlsafe_b64encode(_hmac_key(secret))
    return Fernet(key).encrypt(value.encode("utf-8")).decode("ascii")


def decrypt_token(ciphertext: str, secret: str) -> str:
    """Reverse :func:`encrypt_token`; a wrong key fails closed."""
    from cryptography.fernet import Fernet, InvalidToken

    if not ciphertext or not isinstance(ciphertext, str):
        raise OAuthError("No stored token to decrypt")
    key = base64.urlsafe_b64encode(_hmac_key(secret))
    try:
        return Fernet(key).decrypt(ciphertext.encode("ascii")).decode("utf-8")
    except (InvalidToken, ValueError, UnicodeDecodeError) as exc:
        raise OAuthError("Stored team Drive credentials are unusable") from exc


def build_authorize_url(client_id: str, redirect_uri: str, state: str) -> str:
    """Build Google's consent URL with offline access and the full Drive scope."""
    if not client_id or not redirect_uri or not state:
        raise OAuthError("Google OAuth configuration is incomplete")
    params = {
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": SCOPE,
        "state": state,
        "access_type": "offline",
        "prompt": "consent",
        "include_granted_scopes": "true",
    }
    return f"{AUTHORIZE_URL}?{urlencode(params)}"


def _email_from_id_token(id_token: Any) -> str:
    if not isinstance(id_token, str) or not id_token:
        return ""
    try:
        claims = jwt.decode(id_token, options={"verify_signature": False})
    except Exception:
        return ""
    email = claims.get("email") if isinstance(claims, dict) else None
    return str(email) if isinstance(email, str) else ""


def exchange_code(client_id: str, client_secret: str, redirect_uri: str, code: str) -> dict[str, str]:
    """Exchange a one-time code at Google's token endpoint over HTTPS."""
    if not client_id or not client_secret or not redirect_uri or not code:
        raise OAuthError("Google OAuth configuration is incomplete")
    response = httpx.post(
        TOKEN_URL,
        data={
            "client_id": client_id,
            "client_secret": client_secret,
            "redirect_uri": redirect_uri,
            "code": code,
            "grant_type": "authorization_code",
        },
        timeout=15,
    )
    response.raise_for_status()
    payload = response.json()
    if not isinstance(payload, dict):
        raise OAuthError("Google returned an invalid token response")
    refresh_token = payload.get("refresh_token")
    if not isinstance(refresh_token, str) or not refresh_token:
        raise OAuthError("Google did not return a refresh token")
    granted = str(payload.get("scope") or SCOPE)
    if SCOPE not in granted.split():
        raise OAuthError("Google did not grant the required Drive scope")
    return {
        "refresh_token": refresh_token,
        "access_token": str(payload.get("access_token") or ""),
        "scope": granted,
        "email": _email_from_id_token(payload.get("id_token")),
    }


def app_redirect_path(redirect_uri: str) -> str:
    """Derive the app's base path from a configured or derived callback URI."""
    path = urlparse(redirect_uri or "").path
    for suffix in (CALLBACK_ROUTE_PATH, CALLBACK_PATH):
        if path.endswith(suffix):
            return path[: -len(suffix)]
    return ""


def app_settings(request: Any) -> Any:
    """Use the app's settings when injected, else the production settings."""
    from .config import settings as production_settings

    return getattr(request.app.state, "settings", None) or production_settings


def drive_secret(settings: Any) -> str:
    secret = getattr(settings, "jwt_secret", None)
    if not secret:
        raise OAuthError("No application signing secret is configured")
    return str(secret)


def connected_drive(client: Any, secret: str, team_id: str) -> dict | None:
    """Load a team's private Drive credentials, encrypted at rest in Supabase."""
    rows = client.table("team_drive_connections").select("*").eq("team_id", team_id).execute().get("data") or []
    if not rows:
        return None
    row = rows[0]
    try:
        refresh_token = decrypt_token(str(row.get("encrypted_refresh_token") or ""), secret)
    except Exception:
        # A stale key or corrupt ciphertext must fail closed as "reconnect",
        # never as a generic 500 and never with token material in the response.
        return None
    teams = client.table("teams").select("drive_folder_id,drive_status").eq("id", team_id).execute().get("data") or []
    folder_id = str((teams[0].get("drive_folder_id") if teams else None) or "").strip()
    if not refresh_token or not folder_id:
        return None
    return {
        "refresh_token": refresh_token,
        "folder_id": folder_id,
        "email": str(row.get("email") or ""),
        "status": str((teams[0].get("drive_status") if teams else None) or ""),
    }


def client_id_and_secret(settings: Any) -> tuple[str, str]:
    client_id = str(getattr(settings, "google_client_id", "") or os.environ.get("GOOGLE_CLIENT_ID", "")).strip()
    client_secret = str(
        getattr(settings, "google_client_secret", "") or os.environ.get("GOOGLE_CLIENT_SECRET", "")
    ).strip()
    return client_id, client_secret


__all__ = [
    "CALLBACK_PATH",
    "CALLBACK_ROUTE_PATH",
    "CREATE_TEAM_PATH",
    "SCOPE",
    "STATE_TTL_SECONDS",
    "OAuthError",
    "app_redirect_path",
    "app_settings",
    "build_authorize_url",
    "client_id_and_secret",
    "connected_drive",
    "consume_state",
    "decrypt_token",
    "drive_secret",
    "encrypt_token",
    "exchange_code",
    "extract_drive_folder_id",
    "issue_state",
    "timestamp_iso",
]
