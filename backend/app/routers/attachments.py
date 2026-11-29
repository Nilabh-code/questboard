"""Attachment HTTP endpoints (prefix ``/api/attachments``).

Students only ever see opaque Questboard tokens. Drive file ids, folder ids and
share URLs stay server-side: uploads use the team's private OAuth-authorized
folder and downloads are proxied after an active-team-membership check. The app's client
(``get_db_client`` -> ``get_client()`` in production) owns the attachment rows.
"""

from __future__ import annotations

from typing import Any

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Request,
    Response,
    UploadFile,
    status,
)

from ..db import get_client
from ..deps import AuthUser, get_current_user
from ..drive_oauth import app_settings, drive_secret
from ..services.attachments import (
    drive_for_attachment,
    store_private_attachment,
)
from ..storage import DEFAULT_MIME_TYPE, get_drive

attachments_router = APIRouter(prefix="/api/attachments", tags=["attachments"])

NOT_FOUND = "Attachment not found"
STAFF_POWERS = frozenset({"admin", "teacher", "manage_content", "review_gigs"})


def db_client(request: Request) -> Any:
    """Use the app's injected client in tests, else production get_client()."""
    return getattr(request.app.state, "client", None) or get_client()


def _rows(result: Any) -> list[dict]:
    """Read table results from either FakeSupabase or the production proxy."""
    data = result.get("data") if isinstance(result, dict) else getattr(result, "data", None)
    return [row for row in (data or []) if isinstance(row, dict)]


def _attachment(client: Any, token: str) -> dict | None:
    rows = _rows(
        client.table("attachments").select("*").eq("token", token).execute()
    )
    return rows[0] if rows else None


def _active_member(client: Any, team_id: str, user_id: str) -> bool:
    """Team access is checked against live membership rows, not token claims."""
    rows = _rows(
        client.table("memberships")
        .select("team_id,user_id,status")
        .eq("team_id", team_id)
        .eq("user_id", user_id)
        .eq("status", "active")
        .execute()
    )
    return bool(rows)


def _is_staff(user: AuthUser) -> bool:
    return user.is_admin or bool(STAFF_POWERS.intersection(user.powers))


@attachments_router.post("", status_code=status.HTTP_201_CREATED)
async def upload_attachment(
    request: Request,
    file: UploadFile = File(...),
    team_id: str | None = Form(default=None),
    user: AuthUser = Depends(get_current_user),
    client: Any = Depends(db_client),
) -> dict[str, str]:
    """Store an uploaded file privately and return only an opaque reference."""
    secret = drive_secret(app_settings(request))
    return store_private_attachment(
        client,
        secret,
        user,
        get_drive(),
        file.filename or "attachment",
        file.content_type or DEFAULT_MIME_TYPE,
        await file.read(),
        team_id=team_id,
    )


@attachments_router.get("/{token}/meta")
def attachment_metadata(
    token: str,
    user: AuthUser = Depends(get_current_user),
    client: Any = Depends(db_client),
) -> dict[str, Any]:
    """Admin/teacher-only metadata projection: no Drive ids, links or paths."""
    row = _attachment(client, token)
    if row is None or not _active_member(client, str(row.get("team_id") or ""), user.user_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=NOT_FOUND)
    if not _is_staff(user):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Forbidden")
    return {
        "name": row.get("name") or "attachment",
        "mime_type": row.get("mime_type") or DEFAULT_MIME_TYPE,
        "size": int(row.get("size") or 0),
    }


@attachments_router.get("/{token}")
def download_attachment(
    token: str,
    request: Request,
    user: AuthUser = Depends(get_current_user),
    client: Any = Depends(db_client),
) -> Response:
    """Proxy attachment bytes to an active member of the attachment's team."""
    row = _attachment(client, token)
    if row is None or not _active_member(client, str(row.get("team_id") or ""), user.user_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=NOT_FOUND)

    drive_file_id = row.get("drive_file_id")
    if not drive_file_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=NOT_FOUND)
    secret = drive_secret(app_settings(request))
    bound_drive = drive_for_attachment(client, secret, str(row.get("team_id") or ""), get_drive())
    content = bound_drive.download(str(drive_file_id))
    return Response(
        content=content,
        media_type=str(row.get("mime_type") or DEFAULT_MIME_TYPE),
        headers={
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
            "Content-Disposition": "attachment",
        },
    )


__all__ = ["attachments_router"]
