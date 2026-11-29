"""Real Google sign-in for the Pi demo.

Verifies a Google ID token with Google's tokeninfo endpoint, then provisions a
local demo user and issues the app's normal demo token. The OAuth client secret
is intentionally not used: ID-token verification is done by Google.
"""

import os
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx

from .demo_store import hash_demo_password, new_salt

TOKEN_TTL = timedelta(hours=24)
TOKENINFO_URL = "https://oauth2.googleapis.com/tokeninfo"


def configured_client_id() -> str | None:
    value = (
        os.getenv("GOOGLE_CLIENT_ID") or os.getenv("QB_GOOGLE_CLIENT_ID") or ""
    ).strip()
    return value or None


def exchange_id_token(client: Any, id_token: str) -> dict | None:
    """Return the app token bundle for a valid Google ID token, else None."""
    client_id = configured_client_id()
    if not client_id or not id_token:
        return None

    try:
        response = httpx.get(TOKENINFO_URL, params={"id_token": id_token}, timeout=10.0)
    except httpx.HTTPError:
        return None
    if response.status_code != 200:
        return None

    claims = response.json()
    if claims.get("aud") != client_id:
        return None
    if not str(claims.get("iss", "")).startswith("https://accounts.google.com"):
        return None
    if str(claims.get("email_verified", "")).lower() not in ("true", "1"):
        return None

    subject = claims.get("sub")
    email = claims.get("email")
    if not isinstance(subject, str) or not subject or not isinstance(email, str) or not email:
        return None

    user_id = f"google_{subject}"
    rows = client.table("users").select("*").eq("user_id", user_id).execute()["data"]
    if not rows:
        salt = new_salt()
        client.table("users").insert(
            {
                "id": user_id,
                "user_id": user_id,
                "email": email,
                "name": claims.get("name") or email.split("@", 1)[0],
                "password_hash": hash_demo_password(secrets.token_urlsafe(32), salt),
                "salt": salt,
                "team_id": "",
                "status": "pending",
                "role_id": "",
                "powers": [],
                "category_ids": [],
                "created_at": datetime.now(timezone.utc).isoformat(),
            }
        ).execute()

    token = secrets.token_urlsafe(24)
    now = datetime.now(timezone.utc)
    client.table("demo_tokens").insert(
        {
            "token": token,
            "user_id": user_id,
            "created_at": now.isoformat(),
            "expires_at": (now + TOKEN_TTL).isoformat(),
        }
    ).execute()

    return {
        "access_token": token,
        "user_id": user_id,
        "email": email,
        "name": claims.get("name") or "",
    }


__all__ = ["configured_client_id", "exchange_id_token"]
