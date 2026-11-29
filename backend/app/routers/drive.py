"""Per-team Google Drive OAuth HTTP endpoints.

Only authorize URLs and coarse status reach the browser. Refresh tokens,
client secrets, folder ids and email addresses stay on the server. Server-side
authorization gates every team-scoped endpoint; Supabase RLS is defence in depth.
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
    build_authorize_url,
    client_id_and_secret,
    consume_state,
    drive_secret,
    encrypt_token,
    exchange_code,
    issue_state,
    timestamp_iso,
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
    client_id, client_secret = client_id_and_secret(settings)
    if not client_id or not client_secret:
        raise HTTPException(
            status_code=http_status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Google Drive is not configured",
        )
    secret = drive_secret(settings)
    state = issue_state(client, secret, team_id, user.user_id)
    redirect_uri = _redirect_uri(settings, request)
    client.table("teams").update({"drive_status": "pending"}).eq("id", team_id).execute()
    return {
        "authorize_url": build_authorize_url(client_id, redirect_uri, state),
        "redirect_uri": redirect_uri,
    }


@router.get("/oauth/callback")
def oauth_callback(
    request: Request,
    code: str | None = None,
    state: str | None = None,
    client: Any = Depends(get_db_client),
) -> RedirectResponse:
    """Exchange a one-time code and store the encrypted refresh token."""
    settings = app_settings(request)
    try:
        secret = drive_secret(settings)
    except OAuthError:
        return _redirect(settings, request, False, "not_configured")
    payload = consume_state(client, secret, state or "")
    if not payload or not payload.get("team_id") or not payload.get("user_id"):
        return _redirect(settings, request, False, "invalid_state")
    if not code:
        return _redirect(settings, request, False, "missing_code")
    client_id, client_secret = client_id_and_secret(settings)
    if not client_id or not client_secret:
        return _redirect(settings, request, False, "not_configured")
    try:
        tokens = exchange_code(client_id, client_secret, _redirect_uri(settings, request), code)
        encrypted = encrypt_token(tokens["refresh_token"], secret)
    except OAuthError:
        return _redirect(settings, request, False, "exchange_failed")
    except Exception:  # network/HTTP failures must not leak response details
        return _redirect(settings, request, False, "exchange_failed")

    team_id = str(payload["team_id"])
    row = {
        "team_id": team_id,
        "encrypted_refresh_token": encrypted,
        "scope": tokens["scope"],
        "email": tokens["email"],
        "connected_by": str(payload["user_id"]),
        "updated_at": timestamp_iso(),
    }
    existing = _rows(client.table("team_drive_connections").select("team_id").eq("team_id", team_id).execute())
    if existing:
        client.table("team_drive_connections").update(row).eq("team_id", team_id).execute()
    else:
        client.table("team_drive_connections").insert(row).execute()
    client.table("teams").update({"drive_status": "connected"}).eq("id", team_id).execute()
    return _redirect(settings, request, True)


@teams_drive_router.get("/{team_id}/drive/status")
def drive_status(
    team_id: str,
    user: AuthUser = Depends(get_current_user),
    client: Any = Depends(get_db_client),
) -> dict[str, bool | str]:
    """Coarse connection state only: no token, email, folder or file identifier."""
    _owned_team(user, team_id)
    connections = _rows(
        client.table("team_drive_connections").select("team_id").eq("team_id", team_id).execute()
    )
    teams = _rows(client.table("teams").select("drive_status").eq("id", team_id).execute())
    team_status = str((teams[0].get("drive_status") if teams else None) or "not_connected")
    connected = bool(connections)
    return {
        "connected": connected,
        "status": "connected" if connected else team_status,
    }


__all__ = ["router", "teams_drive_router"]
