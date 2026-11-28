"""Demo-only authentication: fake password, local tokens, no network and no Drive.

`demo1234` is an intentionally fake password for the offline Pi demo; it is not
a real secret and plaintext is never persisted. Only salted sha256 digests are.
"""

import secrets
from datetime import datetime, timedelta, timezone

from .demo_store import hash_demo_password

TOKEN_TTL = timedelta(hours=24)


def _parse_expiry(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except (TypeError, ValueError):
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def login(client, user_id: str, password: str) -> dict | None:
    """Return {'access_token', 'user_id', 'email'} for valid demo creds, else None.

    `user_id` accepts either the demo user id or their email address.
    """
    if not user_id or not password:
        return None

    rows = client.table("users").select("*").eq("user_id", user_id).execute()["data"]
    if not rows:
        rows = client.table("users").select("*").eq("email", user_id).execute()["data"]
    if not rows:
        return None

    user = rows[0]
    expected = user.get("password_hash")
    salt = user.get("salt", "")
    if not expected or not secrets.compare_digest(
        hash_demo_password(password, salt), str(expected)
    ):
        return None

    resolved_id = user.get("user_id") or user.get("id")
    token = secrets.token_urlsafe(24)
    client.table("demo_tokens").insert(
        {
            "token": token,
            "user_id": resolved_id,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "expires_at": (datetime.now(timezone.utc) + TOKEN_TTL).isoformat(),
        }
    ).execute()

    return {
        "access_token": token,
        "user_id": resolved_id,
        "email": user.get("email", ""),
    }


def verify_demo_token(token: str | None, client) -> dict | None:
    """Resolve a persisted demo token to its user context, or None if invalid/expired."""
    if not token:
        return None

    records = client.table("demo_tokens").select("*").eq("token", token).execute()["data"]
    if not records:
        return None
    record = records[0]

    expiry = _parse_expiry(record.get("expires_at"))
    if expiry is not None and expiry <= datetime.now(timezone.utc):
        return None

    user_id = record.get("user_id")
    users = client.table("users").select("*").eq("user_id", user_id).execute()["data"]
    user = users[0] if users else {}

    memberships = (
        client.table("memberships").select("*").eq("user_id", user_id).execute()["data"]
    )
    if not memberships:
        # A fresh demo user has no team yet; allow authentication so they can
        # create one. Team-scoped endpoints still fail require_team with 409.
        return {
            "user_id": user_id,
            "email": user.get("email", ""),
            "team_id": "",
            "status": "pending",
            "role_id": "",
            "powers": [],
            "category_ids": [],
            "is_owner": False,
        }
    membership = next(
        (m for m in memberships if m.get("status") == "active"),
        next((m for m in memberships if m.get("status") == "pending"), memberships[0]),
    )
    role_id = membership.get("role_id") or ""
    role: dict = {}
    grants: list[dict] = []
    if role_id:
        roles = client.table("roles").select("*").eq("id", role_id).execute()["data"]
        role = roles[0] if roles else {}
        grants = (
            client.table("role_categories")
            .select("*")
            .eq("role_id", role_id)
            .execute()["data"]
        )

    powers = list(role.get("powers") or [])
    is_owner = bool(role.get("is_owner"))
    if is_owner and "admin" not in powers:
        powers.append("admin")

    return {
        "user_id": user_id,
        "email": user.get("email", ""),
        "team_id": membership.get("team_id", ""),
        "status": membership.get("status", "pending"),
        "role_id": role_id,
        "powers": powers,
        "category_ids": [
            g["category_id"] for g in grants if g.get("category_id")
        ],
        "is_owner": is_owner,
    }
