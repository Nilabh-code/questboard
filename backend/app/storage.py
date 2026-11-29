"""Private Google Drive storage adapter (server-side only).

Drive is a backend store, never a user-facing one: every team authorizes its
own Google account and files are created inside that team's private folder.
Downloads go through the authenticated attachment proxy. This module exposes
no share/permission operation and never logs credential contents.

Credentials are read from the server environment at call time:

* ``GOOGLE_CLIENT_ID`` / ``GOOGLE_CLIENT_SECRET`` - OAuth app credentials.
* The team's refresh token is decrypted from Supabase for each operation.

Google client libraries are imported lazily so importing the API (and the
test suite) never requires production credentials or optional SDK packages.
"""

from __future__ import annotations

import io
import os
from typing import Any

from .drive_oauth import SCOPE, TOKEN_URI

CLIENT_ID_ENV = "GOOGLE_CLIENT_ID"
CLIENT_SECRET_ENV = "GOOGLE_CLIENT_SECRET"
DEFAULT_MIME_TYPE = "application/octet-stream"
MAX_NAME_LENGTH = 200


def _drive_dependencies() -> tuple[Any, Any, Any]:
    """Import the optional Google SDK pieces only when Drive is actually used."""
    try:
        from google.oauth2.credentials import Credentials
        from googleapiclient.discovery import build
        from googleapiclient.http import MediaIoBaseUpload
    except ImportError as exc:  # pragma: no cover - environment dependent
        raise RuntimeError(
            "Google Drive client libraries are not installed on the server"
        ) from exc
    return Credentials, build, MediaIoBaseUpload


def _required_env(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise RuntimeError(f"Missing required server configuration: {name}")
    return value


def build_drive_service(
    refresh_token: str,
    client_id: str | None = None,
    client_secret: str | None = None,
) -> Any:
    """Build a Drive v3 service from one team's OAuth refresh token."""
    if not refresh_token:
        raise RuntimeError("Missing connected Drive credentials for this team")
    client_id = client_id or _required_env(CLIENT_ID_ENV)
    client_secret = client_secret or _required_env(CLIENT_SECRET_ENV)
    credentials_type, build, _ = _drive_dependencies()
    credentials = credentials_type(
        token=None,
        refresh_token=refresh_token,
        token_uri=TOKEN_URI,
        client_id=client_id,
        client_secret=client_secret,
        scopes=[SCOPE],
    )
    return build("drive", "v3", credentials=credentials, cache_discovery=False)


def safe_filename(name: str | None) -> str:
    """Reduce a client-supplied filename to a plain basename."""
    basename = (name or "attachment").replace("\\", "/").split("/")[-1].strip()
    cleaned = "".join(char for char in basename if char.isprintable())
    return cleaned[:MAX_NAME_LENGTH] or "attachment"


class GoogleDriveStorage:
    """Upload/download opaque attachments in a team's private Drive folder.

    ``service``, ``folder_id`` and OAuth credentials are injectable so tests can
    supply a fake Drive client; production binds a team via :meth:`for_team`.
    There is intentionally no permission/share method.
    """

    def __init__(
        self,
        service: Any | None = None,
        folder_id: str | None = None,
        refresh_token: str | None = None,
        client_id: str | None = None,
        client_secret: str | None = None,
    ) -> None:
        self._service = service
        self._folder_id = folder_id
        self._refresh_token = refresh_token
        self._client_id = client_id
        self._client_secret = client_secret

    def for_team(self, refresh_token: str, folder_id: str) -> "GoogleDriveStorage":
        """Return an adapter bound to one team's OAuth credentials and folder."""
        if self._service is not None:
            return GoogleDriveStorage(service=self._service, folder_id=folder_id)
        return GoogleDriveStorage(
            refresh_token=refresh_token,
            folder_id=folder_id,
            client_id=self._client_id,
            client_secret=self._client_secret,
        )

    @property
    def folder_id(self) -> str:
        return str(self._folder_id or "").strip()

    @property
    def service(self) -> Any:
        if self._service is None:
            self._service = build_drive_service(
                str(self._refresh_token or ""),
                self._client_id,
                self._client_secret,
            )
        return self._service

    def upload(
        self,
        name: str,
        mime_type: str,
        data: bytes,
        team_id: str | None = None,
    ) -> str:
        """Store bytes privately and return the Drive file id to the server only."""
        _, _, media_upload = _drive_dependencies()
        folder_id = self.folder_id
        if not folder_id:
            raise RuntimeError("No private Drive folder is configured for this team")
        metadata: dict[str, Any] = {
            "name": safe_filename(name),
            "parents": [folder_id],
        }
        # No permissions().create(): the file stays private, accessed via proxy.
        response = (
            self.service.files()
            .create(
                body=metadata,
                media_body=media_upload(
                    io.BytesIO(data),
                    mimetype=mime_type or DEFAULT_MIME_TYPE,
                    resumable=False,
                ),
                fields="id",
            )
            .execute()
        )
        file_id = response.get("id") if isinstance(response, dict) else None
        if not file_id:
            raise RuntimeError("Google Drive upload did not return a file id")
        return str(file_id)

    def download(self, file_id: str) -> bytes:
        """Read bytes from Drive; only the backend knows the file id."""
        content = self.service.files().get_media(fileId=file_id).execute()
        return bytes(content)


_drive_storage: GoogleDriveStorage | None = None


def get_drive() -> GoogleDriveStorage:
    """Process-wide adapter; routes depend on this so tests can replace it."""
    global _drive_storage
    if _drive_storage is None:
        _drive_storage = GoogleDriveStorage()
    return _drive_storage


__all__ = [
    "CLIENT_ID_ENV",
    "CLIENT_SECRET_ENV",
    "DEFAULT_MIME_TYPE",
    "GoogleDriveStorage",
    "build_drive_service",
    "get_drive",
    "safe_filename",
]
