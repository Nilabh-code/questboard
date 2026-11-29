"""Per-team Google Drive OAuth HTTP endpoints.

Only an authorize URL and coarse status reach the browser. Every team supplies
its own OAuth client at creation; that client and the resulting refresh token
live in private per-team files, never in the database or a browser response.
Server-side authorization gates every team-scoped endpoint.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, status as http_status
from fastapi.responses import RedirectResponse

from ..deps import AuthUser, get_current_user, get_db_client, require_power, require_team
from ..drive_oauth import (
    CREATE_TEAM_PATH,
    OAuthError,
    app_redirect_path,
    app_settings,
    connected_drive,
    consume_state,
    exchange_team_code,
    issue_state,
    save_team_token,
    team_authorize_url,
    team_client,
    timestamp_iso,
    verify_state,
)

router = APIRouter(prefix="/api/drive", tags=["drive"])
teams_drive_router = APIRouter(prefix="/api/teams", tags=["drive"])

ERRORS = frozenset(
    {
        "invalid_state",
        "missing_code",
        "not_configured",
        "exchange_failed",
        "storage_failed",
    }
)


def _signing_secret(settings: Any) -> str:
    """JWT secret signs OAuth state only; it never encrypts Drive tokens."""
    value = str(getattr(settings, "jwt_secret", "") or "").strip()
    if not value:
        raise OAuthError("No application signing secret is configured")
    return value


def _rows(result: Any) -> list[dict]:
    data = result.get("data") if isinstance(result, dict) else getattr(result, "data", None)
    return [row for row in (data or []) if isinstance(row, dict)]


def _redirect_uri(settings: Any, request: Request) -> str:
    """Explicit config/env wins; otherwise derive the callback from this request."""
    configured = str(getattr(settings, "drive_oauth_redirect_uri", "") or "").strip()
    if configured:
        return configured
    return str(request.url_for("oauth_callback"))


def _app_url(settings: Any, request: Request, success: bool, reason: str = "") -> str:
    if not success and reason not in ERRORS:
        reason = "invalid_state"
    query = "drive=connected" if success else f"drive=error&reason={reason}"
    return f"{app_redirect_path(_redirect_uri(settings, request))}{CREATE_TEAM_PATH}?{query}"


def _redirect(settings: Any, request: Request, success: bool, reason: str = "") -> RedirectResponse:
    return RedirectResponse(url=_app_url(settings, request, success, reason), status_code=http_status.HTTP_302_FOUND)


def _owned_team(user: AuthUser, team_id: str) -> str:
    require_team(user)
    require_power(user, "admin")
    if user.team_id != team_id:
        raise HTTPException(status_code=http_status.HTTP_403_FORBIDDEN, detail="Cannot manage another team")
    return team_id


def _coarse_status(client: Any, settings: Any, team_id: str) -> dict[str, bool | str]:
    connected = connected_drive(client, settings, team_id) is not None
    return {"connected": connected, "status": "ok" if connected else "reconnect"}


@router.get("/oauth/defaults")
def oauth_defaults(request: Request) -> dict[str, str]:
    """The single server-controlled redirect URI the OAuth app must allow."""
    return {"redirect_uri": _redirect_uri(app_settings(request), request)}


@teams_drive_router.post("/{team_id}/drive/connect")
def connect_drive(
    team_id: str,
    request: Request,
    user: AuthUser = Depends(get_current_user),
    client: Any = Depends(get_db_client),
) -> dict[str, str]:
    """Start a consent flow bound to this team and this caller."""
    _owned_team(user, team_id)
    settings = app_settings(request)
    if team_client(team_id, settings) is None:
        raise HTTPException(
            status_code=http_status.HTTP_409_CONFLICT,
            detail="Complete team creation with Drive credentials first",
        )
    try:
        secret = _signing_secret(settings)
    except OAuthError as exc:
        raise HTTPException(status_code=http_status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    state = issue_state(client, secret, team_id, user.user_id)
    redirect_uri = _redirect_uri(settings, request)
    client.table("teams").update({"drive_status": "pending"}).eq("id", team_id).execute()
    return {
        "authorize_url": team_authorize_url(team_id, state, redirect_uri, settings),
        "redirect_uri": redirect_uri,
    }


@router.get("/oauth/callback")
def oauth_callback(
    request: Request,
    code: str | None = None,
    state: str | None = None,
    client: Any = Depends(get_db_client),
) -> RedirectResponse:
    """Exchange a one-time code with the team's client; store its token file."""
    settings = app_settings(request)
    try:
        secret = _signing_secret(settings)
    except OAuthError:
        return _redirect(settings, request, False, "not_configured")
    payload = verify_state(client, secret, state or "")
    if not payload or not payload.get("team_id") or not payload.get("user_id"):
        return _redirect(settings, request, False, "invalid_state")
    if not code:
        return _redirect(settings, request, False, "missing_code")
    team_id = str(payload["team_id"])
    if team_client(team_id, settings) is None:
        return _redirect(settings, request, False, "not_configured")
    try:
        # consume before the network call so a code cannot be replayed
        if consume_state(client, secret, state or "") is None:
            return _redirect(settings, request, False, "invalid_state")
        tokens = exchange_team_code(team_id, code, _redirect_uri(settings, request), settings)
        save_team_token(team_id, tokens, settings)
    except OAuthError:
        return _redirect(settings, request, False, "exchange_failed")
    except Exception:  # network/HTTP failures must not leak response details
        return _redirect(settings, request, False, "exchange_failed")

    client.table("teams").update(
        {
            "drive_status": "connected",
            "drive_connected_by": str(payload["user_id"]),
            "drive_connected_at": timestamp_iso(),
        }
    ).eq("id", team_id).execute()
    return _redirect(settings, request, True)


@router.get("/status")
def drive_status(
    request: Request,
    user: AuthUser = Depends(get_current_user),
    client: Any = Depends(get_db_client),
) -> dict[str, bool | str]:
    """Coarse status of the caller's team: no token, email, folder or id."""
    team_id = require_team(user)
    return _coarse_status(client, app_settings(request), team_id)


@teams_drive_router.get("/{team_id}/drive/status")
def team_drive_status(
    team_id: str,
    request: Request,
    user: AuthUser = Depends(get_current_user),
    client: Any = Depends(get_db_client),
) -> dict[str, bool | str]:
    """Coarse status for an explicitly named team (admin only)."""
    _owned_team(user, team_id)
    return _coarse_status(client, app_settings(request), team_id)


__all__ = ["router", "teams_drive_router"]
