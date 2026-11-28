"""Join-code generation and validation.

Format is pinned by the plan: three uppercase letters, a hyphen, then four
uppercase alphanumerics (``ECO-7K4Q``). Codes live for seven days; rotation
deactivates the previous row, which is then rejected with HTTP 404.
"""

import secrets
import string
from datetime import datetime, timedelta, timezone

CODE_TTL_DAYS = 7
_LETTERS = string.ascii_uppercase
_SUFFIX = string.ascii_uppercase + string.digits


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def generate_code() -> str:
    """Return a cryptographically random code in the pinned format."""
    prefix = "".join(secrets.choice(_LETTERS) for _ in range(3))
    suffix = "".join(secrets.choice(_SUFFIX) for _ in range(4))
    return f"{prefix}-{suffix}"


def _as_utc(value: object) -> datetime | None:
    if isinstance(value, datetime):
        parsed = value
    elif isinstance(value, str):
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
    else:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def is_expired(row: dict, now: datetime | None = None) -> bool:
    expires_at = _as_utc(row.get("expires_at"))
    return expires_at is None or expires_at <= (now or utcnow())


def issue_code(client, team_id: str) -> str:
    """Insert a fresh, unique, seven-day code for ``team_id``."""
    for _ in range(20):
        code = generate_code()
        existing = client.table("join_codes").select("id").eq("code", code).execute()["data"]
        if existing:
            continue
        client.table("join_codes").insert(
            {
                "team_id": team_id,
                "code": code,
                "active": True,
                "expires_at": (utcnow() + timedelta(days=CODE_TTL_DAYS)).isoformat(),
            }
        ).execute()
        return code
    raise RuntimeError("Unable to generate a unique join code")


def lookup_code(client, code: str) -> dict | None:
    """Return the active, unexpired row for ``code``; ``None`` if unusable."""
    normalized = (code or "").strip().upper()
    rows = client.table("join_codes").select().eq("code", normalized).execute()["data"]
    if not rows:
        return None
    row = rows[0]
    if not row.get("active", False) or is_expired(row):
        return None
    return row
