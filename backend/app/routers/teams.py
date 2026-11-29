"""Team HTTP endpoints (prefix ``/api/teams``).

``main.py`` belongs to Task 1 and is not edited here; ``include_routers(app)``
in this package is the single hook the assembled app can call to mount routes.
"""

from fastapi import APIRouter, Depends, HTTPException, Request

from ..db import get_client
from ..deps import AuthUser, require_power, require_team
from ..drive_oauth import app_settings, connected_drive, extract_drive_folder_id
from ..schemas import JoinIn, PendingMemberOut, TeamIn, TeamOut
from ..security import verify_bearer
from ..services import approve_member, join_team, rotate_code
from ..services.teams import create_team

router = APIRouter(prefix="/api/teams", tags=["teams"])


def db_client(request: Request):
    """Use the app's injected client (fake in tests), else the service-role client."""
    return getattr(request.app.state, "client", None) or get_client()


def current_user(request: Request, client=Depends(db_client)) -> AuthUser:
    header = request.headers.get("authorization", "")
    token = header[7:].strip() if header.lower().startswith("bearer ") else ""
    user = verify_bearer(token, client)
    if user is None:
        raise HTTPException(status_code=401, detail="Invalid credentials")
    return user


@router.post("", response_model=TeamOut, status_code=201)
def create_team_endpoint(
    payload: TeamIn,
    request: Request,
    user: AuthUser = Depends(current_user),
    client=Depends(db_client),
) -> TeamOut:
    settings = app_settings(request)
    configured = str(getattr(settings, "drive_oauth_redirect_uri", "") or "").strip()
    redirect_uri = configured or str(request.url_for("oauth_callback"))
    return create_team(client, user.user_id, payload, settings, redirect_uri)


@router.get("/mine")
def list_my_teams(
    user: AuthUser = Depends(current_user),
    client=Depends(db_client),
) -> list[dict]:
    team_id = require_team(user)
    rows = client.table("teams").select("id,name,preset,colour,logo_url").eq("id", team_id).execute()["data"]
    may_see_code = "admin" in user.powers or "manage_members" in user.powers
    codes = (
        client.table("join_codes").select("code").eq("team_id", team_id).eq("active", True).execute()["data"]
        if may_see_code
        else []
    )
    return [
        {
            "team_id": row["id"],
            "name": row.get("name"),
            "preset": row.get("preset"),
            "colour": row.get("colour"),
            "logo_url": row.get("logo_url"),
            "code": codes[0]["code"] if codes else None,
        }
        for row in rows
    ]


@router.post("/join", response_model=PendingMemberOut, status_code=201)
def join_team_endpoint(
    payload: JoinIn,
    user: AuthUser = Depends(current_user),
    client=Depends(db_client),
) -> PendingMemberOut:
    return join_team(client, user.user_id, payload.code)


@router.get("/{team_id}/members")
def list_members(
    team_id: str,
    user: AuthUser = Depends(current_user),
    client=Depends(db_client),
) -> list[dict]:
    require_team(user)
    require_power(user, "manage_members")
    if user.team_id != team_id:
        raise HTTPException(status_code=403, detail="Cannot read another team")
    rows = client.table("memberships").select().eq("team_id", team_id).execute()["data"]
    users = client.table("users").select().execute()["data"]
    by_id = {row["id"]: row for row in users}
    return [
        {
            "user_id": row["user_id"],
            "email": by_id.get(row["user_id"], {}).get("email", ""),
            "name": by_id.get(row["user_id"], {}).get("name"),
            "role_id": row.get("role_id"),
            "status": row.get("status", "pending"),
            "created_at": row.get("created_at", ""),
        }
        for row in rows
    ]


@router.post("/{team_id}/members/{user_id}/approve", response_model=PendingMemberOut)
def approve_member_endpoint(
    team_id: str,
    user_id: str,
    payload: dict,
    user: AuthUser = Depends(current_user),
    client=Depends(db_client),
) -> PendingMemberOut:
    role_id = payload.get("role_id")
    if not role_id:
        raise HTTPException(status_code=422, detail="role_id is required")
    return approve_member(client, team_id, user_id, role_id, user)


@router.post("/{team_id}/drive/folder")
def set_drive_folder(
    team_id: str,
    payload: dict,
    request: Request,
    user: AuthUser = Depends(current_user),
    client=Depends(db_client),
) -> dict[str, bool | str]:
    """Choose the team's private Drive folder after consent (admin only)."""
    require_team(user)
    require_power(user, "admin")
    if user.team_id != team_id:
        raise HTTPException(status_code=403, detail="Cannot manage another team")
    value = str(payload.get("drive_folder_id") or "").strip()
    try:
        folder_id = extract_drive_folder_id(value)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    client.table("teams").update({"drive_folder_id": folder_id}).eq("id", team_id).execute()
    settings = app_settings(request)
    wired = connected_drive(client, settings, team_id) is not None
    return {"connected": wired, "status": "ok" if wired else "reconnect"}


@router.post("/{team_id}/codes/rotate")
def rotate_code_endpoint(
    team_id: str,
    user: AuthUser = Depends(current_user),
    client=Depends(db_client),
) -> dict[str, str]:
    return {"code": rotate_code(client, team_id, user)}
