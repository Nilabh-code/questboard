"""Shared private-attachment storage used by uploads and guide publishing.

Both entry points must apply the same team-scoped checks and return the same
opaque projection: ``{token, name, mime_type, url}``. Drive identifiers and
per-team credentials never leave this module.
"""

from __future__ import annotations

import secrets
from typing import Any

from fastapi import HTTPException, status

from ..deps import AuthUser, require_team
from ..drive_oauth import connected_drive
from ..storage import DEFAULT_MIME_TYPE, safe_filename

NO_CONNECTION = "Google Drive is not connected. Reconnect it in team settings."


def _rows(result: Any) -> list[dict]:
    data = result.get("data") if isinstance(result, dict) else getattr(result, "data", None)
    return [row for row in (data or []) if isinstance(row, dict)]


def _bind_drive(drive: Any, connection: dict) -> Any:
    """Bind a real adapter to one team; injected fakes need no binding."""
    if hasattr(drive, "for_team"):
        return drive.for_team(
            connection["refresh_token"],
            connection["folder_id"],
            connection["client_id"],
            connection["client_secret"],
        )
    return drive


def require_connection(client: Any, settings: Any, team_id: str) -> dict:
    """Fail closed with 409 unless the team has usable connected Drive credentials."""
    connection = connected_drive(client, settings, team_id)
    if not connection:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=NO_CONNECTION)
    return connection


def store_private_attachment(
    client: Any,
    settings: Any,
    user: AuthUser,
    drive: Any,
    name: str,
    mime_type: str,
    data: bytes,
    team_id: str | None = None,
) -> dict[str, str]:
    """Persist bytes in the team's private Drive and return an opaque reference."""
    own_team = require_team(user)
    target_team = team_id or own_team
    if target_team != own_team:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Cannot upload to another team"
        )
    connection = require_connection(client, settings, target_team)
    clean_name = safe_filename(name)
    clean_mime = (mime_type or DEFAULT_MIME_TYPE).split(";")[0].strip() or DEFAULT_MIME_TYPE

    drive_file_id = _bind_drive(drive, connection).upload(
        clean_name, clean_mime, data, team_id=target_team
    )
    token = secrets.token_urlsafe(32)
    result = client.table("attachments").insert(
        {
            "token": token,
            "team_id": target_team,
            "drive_file_id": drive_file_id,
            "name": clean_name,
            "mime_type": clean_mime,
            "size": len(data),
            "uploaded_by": user.user_id,
        }
    ).execute()
    if not _rows(result):
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not store attachment",
        )
    return {
        "token": token,
        "name": clean_name,
        "mime_type": clean_mime,
        "url": f"/api/attachments/{token}",
    }


def drive_for_attachment(client: Any, settings: Any, team_id: str, drive: Any) -> Any:
    """Bind a proxy download to the owning team's credentials."""
    return _bind_drive(drive, require_connection(client, settings, team_id))


__all__ = [
    "NO_CONNECTION",
    "drive_for_attachment",
    "require_connection",
    "store_private_attachment",
]
