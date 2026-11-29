"""Production Google sign-in: verify the ID token with Google, then issue an app JWT.

The bearer token is this service's own HS256 JWT (the same token format the
existing `security.verify_bearer` accepts). No demo password, local token table
or Supabase Auth provider session is involved.
"""

import os
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx
import jwt

from .config import settings

TOKEN_TTL = timedelta(hours=24)
TOKENINFO_URL = "https://oauth2.googleapis.com/tokeninfo"
GOOGLE_ISSUERS = ("https://accounts.google.com", "accounts.google.com")


def configured_client_id() -> str | None:
    value = (
        os.getenv("GOOGLE_CLIENT_ID") or os.getenv("QB_GOOGLE_CLIENT_ID") or ""
    ).strip()
    return value or None


def _rows(result: Any) -> list[dict]:
    """Accept dict results (tests/facade) and supabase-py APIResponse shapes."""
    data = result.get("data") if isinstance(result, dict) else getattr(result, "data", None)
    return [row for row in (data or []) if isinstance(row, dict)]


def _verified_claims(id_token: str) -> dict | None:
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


def exchange_id_token(
    client: Any, id_token: str, secret: str | None = None
) -> dict | None:
    """Return the app token bundle for a valid Google ID token, else None.

    The Google identity is provisioned as a regular `users` row in Supabase;
    role and category grants still come from membership rows on later requests.
    """
    claims = _verified_claims(id_token)
    if claims is None:
        return None

    subject = claims["sub"]
    email = claims["email"]
    name = claims.get("name") or email.split("@", 1)[0]
    user_id = f"google_{subject}"
    table = client.table("users")
    existing = _rows(table.select("*").eq("id", user_id).execute())
    if not existing:
        existing = _rows(table.select("*").eq("user_id", user_id).execute())

    profile = {
        "user_id": user_id,
        "email": email,
        "name": name,
    }
    if existing:
        client.table("users").update(profile).eq("id", user_id).execute()
    else:
        client.table("users").insert(
            {
                "id": user_id,
                **profile,
                "team_id": "",
                "status": "pending",
                "role_id": "",
                "powers": [],
                "category_ids": [],
                "created_at": datetime.now(timezone.utc).isoformat(),
            }
        ).execute()

    return {
        "access_token": issue_app_token(user_id, email, secret),
        "token_type": "bearer",
        "user_id": user_id,
        "email": email,
        "name": name,
    }


__all__ = ["configured_client_id", "exchange_id_token", "issue_app_token"]
