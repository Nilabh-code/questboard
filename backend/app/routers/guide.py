"""Team guide endpoints (issue #2).

The guide is an ordinary private attachment whose opaque proxy token is
recorded in ``team_guides``. Published guides are opened through the same
authenticated attachment proxy, never through a raw Drive URL.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile, status

from ..deps import AuthUser, get_current_user, get_db_client, require_power, require_team
from ..drive_oauth import app_settings, drive_secret, timestamp_iso
from ..services.attachments import store_private_attachment
from ..storage import DEFAULT_MIME_TYPE, get_drive

router = APIRouter(prefix="/api/guide", tags=["guide"])

PUBLISH_POWER = "manage_content"
NOT_FOUND = "Guide not found"


def _rows(result: Any) -> list[dict]:
    data = result.get("data") if isinstance(result, dict) else getattr(result, "data", None)
    return [row for row in (data or []) if isinstance(row, dict)]


def _can_publish(user: AuthUser) -> bool:
    return user.is_admin or PUBLISH_POWER in user.powers


@router.get("/status")
def guide_status(user: AuthUser = Depends(get_current_user), client: Any = Depends(get_db_client)) -> dict[str, bool]:
    team_id = require_team(user)
    rows = _rows(client.table("team_guides").select("team_id").eq("team_id", team_id).execute())
    return {"published": bool(rows), "can_publish": _can_publish(user)}


@router.post("/publish", status_code=status.HTTP_201_CREATED)
async def publish_guide(
    request: Request,
    file: UploadFile = File(...),
    user: AuthUser = Depends(get_current_user),
    client: Any = Depends(get_db_client),
) -> dict[str, str]:
    """Upload the guide through the private attachment proxy for this team."""
    require_power(user, PUBLISH_POWER)
    team_id = require_team(user)
    secret = drive_secret(app_settings(request))
    attachment = store_private_attachment(
        client,
        secret,
        user,
        get_drive(),
        file.filename or "guide",
        file.content_type or DEFAULT_MIME_TYPE,
        await file.read(),
    )
    row = {
        "team_id": team_id,
        "attachment_token": attachment["token"],
        "name": attachment["name"],
        "mime_type": attachment["mime_type"],
        "published_by": user.user_id,
        "updated_at": timestamp_iso(),
    }
    existing = _rows(client.table("team_guides").select("team_id").eq("team_id", team_id).execute())
    if existing:
        client.table("team_guides").update(row).eq("team_id", team_id).execute()
    else:
        client.table("team_guides").insert(row).execute()
    return attachment


@router.get("")
def read_guide(
    user: AuthUser = Depends(get_current_user),
    client: Any = Depends(get_db_client),
) -> dict[str, str]:
    """Return the same opaque projection as the attachment upload response."""
    team_id = require_team(user)
    guides = _rows(client.table("team_guides").select("*").eq("team_id", team_id).execute())
    if not guides:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=NOT_FOUND)
    token = str(guides[0].get("attachment_token") or "")
    attachments = _rows(
        client.table("attachments").select("*").eq("token", token).eq("team_id", team_id).execute()
    )
    if not attachments:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=NOT_FOUND)
    row = attachments[0]
    return {
        "token": token,
        "name": str(row.get("name") or "guide"),
        "mime_type": str(row.get("mime_type") or DEFAULT_MIME_TYPE),
        "url": f"/api/attachments/{token}",
    }


__all__ = ["router"]
