"""FastAPI dependencies and server-side role/category guards.

Every guard fails closed: pending/removed members cannot read team data,
missing memberships are a 409, and every other denial is a 403.
"""

from typing import Any

from fastapi import Depends, Header, HTTPException, Request, status

from .db import get_client
from .security import AuthUser, verify_bearer

UNAUTHORIZED = "Invalid or expired credentials"


def get_db_client(request: Request) -> Any:
    """Use the app's client (overridable in tests), falling back to get_client()."""
    return getattr(request.app.state, "client", None) or get_client()


def get_current_user(
    authorization: str | None = Header(default=None),
    client: Any = Depends(get_db_client),
) -> AuthUser:
    """Resolve the Bearer JWT to an AuthUser; bad tokens are always 401."""
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization[7:].strip()
    else:
        token = ""
    user = verify_bearer(token, client)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=UNAUTHORIZED,
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


def require_team(user: AuthUser) -> str:
    """Return the caller's team id; only approved active members get team data."""
    if not user.team_id:
        raise HTTPException(status_code=409, detail="No team membership")
    if user.status != "active":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Team membership is not active",
        )
    return user.team_id


def require_power(user: AuthUser, power: str) -> AuthUser:
    """Require a role power; owners/admins bypass the power list."""
    require_team(user)
    if user.is_admin or power in user.powers:
        return user
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN, detail=f"Missing power: {power}"
    )


def require_category(user: AuthUser, category_id: str) -> None:
    """Require a category grant; owners/admins bypass the grant list."""
    require_team(user)
    if user.is_admin or category_id in user.category_ids:
        return None
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail=f"Category not granted: {category_id}",
    )


def visible_categories(user: AuthUser, categories: list[dict]) -> list[dict]:
    """Filter categories to the caller's team and role grants.

    Pending/removed callers see nothing. A category row without a team_id is
    assumed to be pre-scoped by the caller; a foreign team_id is always hidden.
    """
    if user.status != "active" or not user.team_id:
        return []
    if user.is_admin:
        return [
            c for c in categories
            if not c.get("team_id") or c["team_id"] == user.team_id
        ]
    granted = set(user.category_ids)
    return [
        c for c in categories
        if c.get("id") in granted
        and (not c.get("team_id") or c["team_id"] == user.team_id)
    ]


__all__ = [
    "AuthUser",
    "get_current_user",
    "get_db_client",
    "require_category",
    "require_power",
    "require_team",
    "visible_categories",
]
