"""Gig HTTP endpoints (prefix ``/api/gigs``).

Every route resolves the caller with the existing Bearer-token dependency and
delegates the authorization decision to the frozen Task 2 services. Routers add
no client-side permissions: the service layer owns category grants, team
boundaries, the single-active-group rule and ledger idempotency.
"""

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status

from ..deps import AuthUser, get_current_user, get_db_client, require_team
from ..services.gigs import (
    add_comment,
    add_version,
    approve_group,
    claim_gig,
    create_gig,
    get_gig,
    list_comments,
    list_gigs,
    request_changes,
    submit_group,
)

gigs_router = APIRouter(prefix="/api/gigs", tags=["gigs"])


def _group_member_ids(client: Any, group_id: str) -> list[str]:
    """User ids only — no names, emails or other group fields."""
    rows = (
        client.table("group_members").select("user_id").eq("group_id", group_id).execute()["data"]
    )
    return sorted({str(row["user_id"]) for row in rows if row.get("user_id")})


def _text(payload: dict | str) -> str:
    """Read review/comment text from either a JSON body or a plain string."""
    if isinstance(payload, str):
        return payload
    for key in ("comment", "body", "text"):
        if payload.get(key):
            return str(payload[key])
    return ""


@gigs_router.post("", status_code=status.HTTP_201_CREATED)
def create_gig_endpoint(
    payload: dict,
    user: AuthUser = Depends(get_current_user),
    client: Any = Depends(get_db_client),
) -> dict:
    return create_gig(client, user, payload)


@gigs_router.get("")
def list_gigs_endpoint(
    team_id: str | None = None,
    user: AuthUser = Depends(get_current_user),
    client: Any = Depends(get_db_client),
) -> list[dict]:
    own_team = require_team(user)
    if team_id and team_id != own_team:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Cannot read another team"
        )
    return list_gigs(client, user, own_team)


@gigs_router.get("/{gig_id}")
def get_gig_endpoint(
    gig_id: str,
    user: AuthUser = Depends(get_current_user),
    client: Any = Depends(get_db_client),
) -> dict:
    return get_gig(client, user, gig_id)


@gigs_router.get("/{gig_id}/groups")
def list_groups_endpoint(
    gig_id: str,
    user: AuthUser = Depends(get_current_user),
    client: Any = Depends(get_db_client),
) -> list[dict]:
    """Read-scoped group projection permitted by the controller ruling.

    ``get_gig`` enforces the team boundary and the caller's category grant
    before any group row is read; only groups of that gig are returned.
    """
    get_gig(client, user, gig_id)
    groups = []
    for row in (
        client.table("gig_groups")
        .select("*")
        .eq("gig_id", gig_id)
        .execute()["data"]
    ):
        projected = dict(row)
        projected["member_ids"] = _group_member_ids(client, str(row.get("id") or ""))
        groups.append(projected)
    return groups


@gigs_router.get("/{gig_id}/groups/{group_id}/versions")
def list_versions_endpoint(
    gig_id: str,
    group_id: str,
    user: AuthUser = Depends(get_current_user),
    client: Any = Depends(get_db_client),
) -> list[dict]:
    """Read-scoped version projection, gated by the same gig check."""
    get_gig(client, user, gig_id)
    return [
        dict(row)
        for row in client.table("versions")
        .select("*")
        .eq("gig_id", gig_id)
        .eq("group_id", group_id)
        .execute()["data"]
    ]


@gigs_router.post("/{gig_id}/claim", status_code=status.HTTP_201_CREATED)
def claim_gig_endpoint(
    gig_id: str,
    user: AuthUser = Depends(get_current_user),
    client: Any = Depends(get_db_client),
) -> dict:
    return claim_gig(client, user, gig_id)


@gigs_router.post(
    "/{gig_id}/groups/{group_id}/versions", status_code=status.HTTP_201_CREATED
)
def add_version_endpoint(
    gig_id: str,
    group_id: str,
    payload: dict,
    user: AuthUser = Depends(get_current_user),
    client: Any = Depends(get_db_client),
) -> dict:
    return add_version(client, user, gig_id, group_id, payload)


@gigs_router.post("/{gig_id}/groups/{group_id}/submit")
def submit_group_endpoint(
    gig_id: str,
    group_id: str,
    user: AuthUser = Depends(get_current_user),
    client: Any = Depends(get_db_client),
) -> dict:
    return submit_group(client, user, gig_id, group_id)


@gigs_router.post("/{gig_id}/groups/{group_id}/request-changes")
def request_changes_endpoint(
    gig_id: str,
    group_id: str,
    payload: dict | str,
    user: AuthUser = Depends(get_current_user),
    client: Any = Depends(get_db_client),
) -> dict:
    return request_changes(client, user, gig_id, group_id, _text(payload))


@gigs_router.post("/{gig_id}/groups/{group_id}/approve")
def approve_group_endpoint(
    gig_id: str,
    group_id: str,
    payload: dict | str,
    user: AuthUser = Depends(get_current_user),
    client: Any = Depends(get_db_client),
) -> dict:
    return approve_group(client, user, gig_id, group_id, _text(payload))


@gigs_router.get("/{gig_id}/groups/{group_id}/comments")
def list_comments_endpoint(
    gig_id: str,
    group_id: str,
    user: AuthUser = Depends(get_current_user),
    client: Any = Depends(get_db_client),
) -> list[dict]:
    return list_comments(client, user, gig_id, group_id)


@gigs_router.post(
    "/{gig_id}/groups/{group_id}/comments", status_code=status.HTTP_201_CREATED
)
def add_comment_endpoint(
    gig_id: str,
    group_id: str,
    payload: dict | str,
    user: AuthUser = Depends(get_current_user),
    client: Any = Depends(get_db_client),
) -> dict:
    return add_comment(client, user, gig_id, group_id, _text(payload))


__all__ = ["gigs_router"]
