"""Server-only Google Drive OAuth helpers for issue #2.

Everything in this module stays on the server: signed single-use state, code
exchange over HTTPS, and per-team OAuth client/token files. Each team brings
its own Google OAuth client; there is no application-wide Drive client and no
host credential fallback. Files live under ``QB_DRIVE_TOKEN_DIR`` (default
``.tokens``), are written atomically with 0600 permissions, and never appear
in a browser response. No Google SDK credential is imported until a Drive
service is actually built.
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
from pathlib import Path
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


# --- per-team OAuth client and token files ---------------------------------

_TEAM_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]+$")
_TOKEN_FIELDS = (
    "token",
    "access_token",
    "refresh_token",
    "scope",
    "email",
    "token_uri",
    "updated_at",
)


def _resolve_settings(settings: Any | None = None) -> Any:
    if settings is not None:
        return settings
    from .config import settings as production_settings

    return production_settings


def _checked_team_id(team_id: str) -> str:
    """A team id must be a single path component: no traversal, no separators."""
    value = str(team_id or "").strip()
    if not _TEAM_ID_PATTERN.fullmatch(value):
        raise OAuthError("Invalid team id")
    return value


def _token_root(settings: Any | None = None) -> Path:
    # The environment variable is the deployment override, then a caller's
    # setting, then the shipped default. Nothing here reads any
    # application-wide Google client id or secret.
    root = os.environ.get("QB_DRIVE_TOKEN_DIR", "").strip()
    if not root:
        root = str(getattr(_resolve_settings(settings), "drive_token_dir", "") or "").strip()
    return Path(root or ".tokens").expanduser()


def _team_token_dir(team_id: str, settings: Any | None = None) -> Path:
    return _token_root(settings) / "teams" / _checked_team_id(team_id)


def _token_path(team_id: str, filename: str, settings: Any | None = None) -> Path:
    if filename not in {"oauth_client.json", "token.json"}:
        raise OAuthError("Invalid Drive token file")
    return _team_token_dir(team_id, settings) / filename


def _write_private_json(path: Path, payload: dict) -> None:
    """Create a 0600 file and atomically replace any previous version."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{secrets.token_hex(8)}.tmp")
    try:
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, separators=(",", ":"), sort_keys=True)
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            tmp.unlink()


def set_team_client(
    team_id: str,
    client_id: str,
    client_secret: str,
    redirect_uri: str = "",
    settings: Any | None = None,
) -> None:
    """Store one team's own OAuth client for consent and the code exchange."""
    cid = str(client_id or "").strip()
    secret = str(client_secret or "").strip()
    if not cid or not secret:
        raise OAuthError("Each team needs its own Google OAuth client id and secret")
    _write_private_json(
        _token_path(team_id, "oauth_client.json", settings),
        {
            "client_id": cid,
            "client_secret": secret,
            "redirect_uri": str(redirect_uri or "").strip(),
        },
    )


def team_client(team_id: str, settings: Any | None = None) -> dict | None:
    """Read this team's client, or ``None`` when it was never configured."""
    path = _token_path(team_id, "oauth_client.json", settings)
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text("utf-8"))
    except (ValueError, OSError):
        return None
    if not isinstance(data, dict):
        return None
    cid = str(data.get("client_id") or "").strip()
    secret = str(data.get("client_secret") or "").strip()
    if not cid or not secret:
        return None
    return {
        "client_id": cid,
        "client_secret": secret,
        "redirect_uri": str(data.get("redirect_uri") or "").strip(),
    }


def team_token_exists(team_id: str, settings: Any | None = None) -> bool:
    return _token_path(team_id, "token.json", settings).is_file()


def save_team_token(team_id: str, payload: dict, settings: Any | None = None) -> None:
    """Persist only the fields the backend adapter needs for this team."""
    if not isinstance(payload, dict) or not str(payload.get("refresh_token") or "").strip():
        raise OAuthError("No usable refresh token to store")
    clean = {
        key: str(payload[key])
        for key in _TOKEN_FIELDS
        if key in payload and isinstance(payload[key], str)
    }
    _write_private_json(_token_path(team_id, "token.json", settings), clean)


def read_team_token(team_id: str, settings: Any | None = None) -> dict | None:
    path = _token_path(team_id, "token.json", settings)
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text("utf-8"))
    except (ValueError, OSError):
        return None
    if not isinstance(data, dict) or not str(data.get("refresh_token") or "").strip():
        return None
    return data


def team_authorize_url(
    team_id: str, state: str, redirect_uri: str = "", settings: Any | None = None
) -> str:
    """Build the consent URL using only this team's stored client."""
    client = team_client(team_id, settings)
    if client is None:
        raise OAuthError("This team has not configured its Google OAuth client")
    uri = str(redirect_uri or "").strip() or client.get("redirect_uri") or ""
    return build_authorize_url(client["client_id"], uri, state)


def exchange_team_code(
    team_id: str, code: str, redirect_uri: str = "", settings: Any | None = None
) -> dict:
    """Exchange a code with the stored team client; never with a global one."""
    client = team_client(team_id, settings)
    if client is None:
        raise OAuthError("This team has not configured its Google OAuth client")
    uri = str(redirect_uri or "").strip() or client.get("redirect_uri") or ""
    return exchange_code(client["client_id"], client["client_secret"], uri, code)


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


def verify_state(client: Any, secret: str, state: str) -> dict | None:
    """Verify signature, expiry and the unused server row without consuming."""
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
    return payload


def consume_state(client: Any, secret: str, state: str) -> dict | None:
    """Atomically consume a verified state; replay is always rejected."""
    payload = verify_state(client, secret, state)
    if payload is None:
        return None
    consumed = (
        client.table("oauth_states")
        .update({"used_at": _iso(_timestamp())})
        .eq("nonce", payload["nonce"])
        .is_("used_at", "null")
        .execute()
        .get("data")
        or []
    )
    return payload if consumed else None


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


def connected_drive(client: Any, settings: Any, team_id: str) -> dict | None:
    """Load what a Drive adapter needs, or ``None`` when the team isn't wired.

    The folder id lives in the database; the client and refresh token live in
    private per-team files under ``QB_DRIVE_TOKEN_DIR``. A missing piece means
    the user must reconnect — no fallback to any application-wide credential.
    """
    teams = (
        client.table("teams")
        .select("drive_folder_id,drive_status")
        .eq("id", team_id)
        .execute()
        .get("data")
        or []
    )
    folder_id = str((teams[0].get("drive_folder_id") if teams else None) or "").strip()
    if not folder_id:
        return None
    token = read_team_token(team_id, settings)
    team_oauth_client = team_client(team_id, settings)
    if token is None or team_oauth_client is None:
        return None
    return {
        "refresh_token": str(token.get("refresh_token") or ""),
        "folder_id": folder_id,
        "client_id": team_oauth_client["client_id"],
        "client_secret": team_oauth_client["client_secret"],
        "email": str(token.get("email") or ""),
    }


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
    "connected_drive",
    "consume_state",
    "exchange_code",
    "exchange_team_code",
    "extract_drive_folder_id",
    "issue_state",
    "read_team_token",
    "save_team_token",
    "set_team_client",
    "team_authorize_url",
    "team_client",
    "team_token_exists",
    "timestamp_iso",
    "verify_state",
]
