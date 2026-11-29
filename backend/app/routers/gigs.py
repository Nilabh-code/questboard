"""Gig HTTP endpoints (prefix ``/api/gigs``).

Every route resolves the caller with the existing Bearer-token dependency and
delegates the authorization decision to the frozen Task 2 services. Routers add
no client-side permissions: the service layer owns category grants, team
boundaries, the single-active-group rule and ledger idempotency.
"""

from inspect import Parameter, signature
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


def _text(payload: dict | str) -> str:
    """Read review/comment text from either a JSON body or a plain string."""
    if isinstance(payload, str):
        return payload
    for key in ("comment", "body", "text"):
        if payload.get(key):
            return str(payload[key])
    return ""


def _add_comment(
    client: Any, user: AuthUser, gig_id: str, group_id: str, payload: dict | str
) -> dict:
    """Bridge the comment body to either supported Task 2 parameter shape.

    The frozen Task 2 contract names ``add_comment`` but leaves its last
    parameter unspecified; accept both a ``payload`` object and a raw string.
    """
    body = _text(payload)
    try:
        params = [
            parameter
            for parameter in signature(add_comment).parameters.values()
            if parameter.kind
            in (Parameter.POSITIONAL_ONLY, Parameter.POSITIONAL_OR_KEYWORD)
        ]
    except (TypeError, ValueError):  # pragma: no cover - defensive only
        params = []
    takes_payload = False
    if len(params) > 4:
        parameter = params[4]
        annotation = parameter.annotation
        takes_payload = parameter.name in {
            "payload",
            "data",
            "comment_in",
            "commentin",
        } or (isinstance(annotation, type) and hasattr(annotation, "model_validate"))
    if takes_payload:
        return add_comment(client, user, gig_id, group_id, {"body": body})
    return add_comment(client, user, gig_id, group_id, body)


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
    return _add_comment(client, user, gig_id, group_id, payload)


__all__ = ["gigs_router"]
