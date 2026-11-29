"""Production Google sign-in: verify the ID token with Google, then issue an app JWT.

The bearer token is this service's own HS256 JWT (the same token format the
existing `security.verify_bearer` accepts). No demo password, local token table
or Supabase Auth provider session is involved.
"""

import os
import threading
import time
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx
import jwt

from .config import settings

TOKEN_TTL = timedelta(hours=24)
TOKENINFO_URL = "https://oauth2.googleapis.com/tokeninfo"
GOOGLE_ISSUERS = ("https://accounts.google.com", "accounts.google.com")
NONCE_TTL_SECONDS = 600

_used_nonces: dict[str, float] = {}
_nonce_lock = threading.Lock()


def configured_client_id() -> str | None:
    value = (
        os.getenv("GOOGLE_CLIENT_ID") or os.getenv("QB_GOOGLE_CLIENT_ID") or ""
    ).strip()
    return value or None


def _rows(result: Any) -> list[dict]:
    """Accept dict results (tests/facade) and supabase-py APIResponse shapes."""
    data = result.get("data") if isinstance(result, dict) else getattr(result, "data", None)
    return [row for row in (data or []) if isinstance(row, dict)]


def _consume_nonce(nonce: str | None) -> bool:
    """Bind the verified Google claims to this browser's one-time nonce."""
    if not isinstance(nonce, str) or not nonce.strip():
        return False
    expected = nonce.strip()
    now = time.time()
    with _nonce_lock:
        for key, expires_at in list(_used_nonces.items()):
            if expires_at <= now:
                _used_nonces.pop(key, None)
        if expected in _used_nonces:
            return False
        _used_nonces[expected] = now + NONCE_TTL_SECONDS
    return True


def _verified_claims(id_token: str, nonce: str | None) -> dict | None:
    """Return Google's claims only for a token minted for this app."""
    client_id = configured_client_id()
    if not client_id or not id_token:
        return None

    try:
        response = httpx.get(TOKENINFO_URL, params={"id_token": id_token}, timeout=10.0)
    except httpx.HTTPError:
        return None
    if response.status_code != 200:
        return None

    try:
        claims = response.json()
    except (ValueError, TypeError):
        return None
    if not isinstance(claims, dict):
        return None
    if claims.get("aud") != client_id:
        return None
    if claims.get("iss") not in GOOGLE_ISSUERS:
        return None
    if str(claims.get("email_verified", "")).lower() not in ("true", "1"):
        return None
    if claims.get("nonce") != (nonce or "").strip():
        return None
    if not _consume_nonce(nonce):
        return None

    expiry = claims.get("exp")
    if expiry is not None:
        try:
            if float(expiry) <= datetime.now(timezone.utc).timestamp():
                return None
        except (TypeError, ValueError):
            return None

    subject = claims.get("sub")
    email = claims.get("email")
    if not isinstance(subject, str) or not subject:
        return None
    if not isinstance(email, str) or not email:
        return None
    return claims


def issue_app_token(user_id: str, email: str, secret: str | None = None) -> str:
    """Sign the normal Questboard JWT used by every authenticated endpoint."""
    key = secret or settings.jwt_secret
    if not key:
        raise RuntimeError("JWT secret is not configured")
    now = datetime.now(timezone.utc)
    return jwt.encode(
        {
            "sub": user_id,
            "email": email,
            "iat": now,
            "exp": now + TOKEN_TTL,
        },
        key,
        algorithm="HS256",
    )


def _user_by_email(client: Any, email: str) -> dict | None:
    rows = _rows(
        client.table("users")
        .select("id,email,name")
        .eq("email", email)
        .execute()
    )
    return rows[0] if rows else None


def exchange_id_token(
    client: Any,
    id_token: str,
    *,
    nonce: str | None = None,
    secret: str | None = None,
) -> dict | None:
    """Return the app token bundle for a verified Google ID token.

    The Google identity is provisioned as a regular `users` row in Supabase;
    its UUID primary key becomes the app JWT subject. Role and category grants
    still come from membership rows on later requests.
    """
    claims = _verified_claims(id_token, nonce)
    if claims is None:
        return None

    email = claims["email"]
    name = claims.get("name") or email.split("@", 1)[0]
    user = _user_by_email(client, email)
    if user is None:
        inserted = _rows(
            client.table("users").insert({"email": email, "name": name}).execute()
        )
        user = inserted[0] if inserted else _user_by_email(client, email)
    else:
        client.table("users").update({"name": name}).eq("id", user["id"]).execute()

    user_id = user.get("id") if user else None
    if not user_id:
        return None

    return {
        "access_token": issue_app_token(str(user_id), email, secret),
        "token_type": "bearer",
        "user_id": str(user_id),
        "email": email,
        "name": name,
    }


__all__ = [
    "configured_client_id",
    "exchange_id_token",
    "issue_app_token",
]
