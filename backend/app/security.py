"""App JWT verification and loading of the caller's role/category grants.

The service-role key never reaches the browser: the browser sends the app's
HS256 JWT, its signature is checked against the server-side JWT secret, and
only then are the user's memberships, role and category grants loaded.
Demo tokens are never accepted here.
"""

from dataclasses import dataclass, field
from typing import Any

import jwt
from jwt.exceptions import InvalidTokenError

from .config import settings

ALGORITHMS = ("HS256",)
ADMIN_POWER = "admin"


@dataclass
class AuthUser:
    """The effective permissions of a verified caller, resolved server-side.

    `powers` contains ``admin`` when the role is the team's owner role, so
    owner/admin bypass is a single check for every guard.
    """

    user_id: str
    email: str
    team_id: str
    status: str
    role_id: str
    powers: list[str] = field(default_factory=list)
    category_ids: list[str] = field(default_factory=list)
    is_owner: bool = False

    @property
    def is_admin(self) -> bool:
        return self.is_owner or ADMIN_POWER in self.powers


def _rows(result: Any) -> list[dict]:
    """Accept both the dict returned by FakeSupabase and supabase-py's response."""
    data = result.get("data") if isinstance(result, dict) else getattr(result, "data", None)
    return [row for row in (data or []) if isinstance(row, dict)]


def _first_query(client: Any, table: str, column: str, value: Any) -> dict:
    rows = _rows(
        client.table(table).select("*").eq(column, value).execute()
    )
    return rows[0] if rows else {}


def decode_token(token: str, secret: str | None = None) -> dict | None:
    """Verify an app HS256 JWT; return its claims or None if invalid."""
    if not isinstance(token, str) or not token.strip():
        return None
    raw = token.strip()
    if raw.lower().startswith("bearer "):
        raw = raw[7:].strip()
    if not raw:
        return None
    try:
        claims = jwt.decode(
            raw,
            secret or settings.jwt_secret,
            algorithms=list(ALGORITHMS),
            options={"require": ["sub"]},
        )
    except (InvalidTokenError, TypeError, ValueError):
        return None
    if not isinstance(claims.get("sub"), str) or not claims["sub"]:
        return None
    return claims


def verify_bearer(token: str, client: Any, secret: str | None = None) -> AuthUser | None:
    """Verify the token and load the caller's team, role and category grants.

    Invalid/expired tokens and unknown users return None. A signed-in user with
    no membership yet is authenticated with an empty team so they can create a
    team; team-scoped guards still reject them (409 from require_team).
    """
    claims = decode_token(token, secret)
    if claims is None:
        return None

    user_id = claims["sub"]
    user = _first_query(client, "users", "id", user_id)
    if not user:
        user = _first_query(client, "users", "user_id", user_id)
    if not user:
        return None

    memberships = _rows(
        client.table("memberships").select("*").eq("user_id", user_id).execute()
    )
    if not memberships:
        return AuthUser(
            user_id=user_id,
            email=user.get("email") or claims.get("email") or "",
            team_id="",
            status="pending",
            role_id="",
            powers=[],
            category_ids=[],
        )
    # A caller may belong to more than one team; active membership wins, then
    # pending (which still cannot read team data until approved).
    membership = next(
        (m for m in memberships if m.get("status") == "active"),
        next((m for m in memberships if m.get("status") == "pending"), memberships[0]),
    )
    role_id = membership.get("role_id") or ""
    role = _first_query(client, "roles", "id", role_id) if role_id else {}
    if role and role.get("team_id") and role.get("team_id") != membership.get("team_id"):
        role = {}
        role_id = ""

    powers = list(role.get("powers") or [])
    is_owner = bool(role.get("is_owner"))
    if is_owner and ADMIN_POWER not in powers:
        powers.append(ADMIN_POWER)

    category_ids: list[str] = []
    if role_id:
        grants = _rows(
            client.table("role_categories").select("*").eq("role_id", role_id).execute()
        )
        category_ids = [g["category_id"] for g in grants if g.get("category_id")]

    return AuthUser(
        user_id=user_id,
        email=user.get("email") or claims.get("email") or "",
        team_id=membership.get("team_id") or "",
        status=membership.get("status") or "",
        role_id=role_id,
        powers=powers,
        category_ids=category_ids,
        is_owner=is_owner,
    )


__all__ = ["AuthUser", "decode_token", "verify_bearer"]
