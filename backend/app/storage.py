"""Private Google Drive storage adapter (server-side only).

Drive is a backend store, never a user-facing one: files are created inside a
private service-account folder and are reachable exclusively through opaque
Questboard attachment tokens. This module deliberately exposes no share,
permission or public-link operation, and never logs credential contents.

Credentials come from server environment variables:

* ``GOOGLE_DRIVE_SERVICE_ACCOUNT_JSON`` - path to the service-account JSON file.
* ``GOOGLE_DRIVE_FOLDER_ID`` - id of the private Drive folder owned by it.

The Google client libraries are imported lazily so importing the API (and the
test suite) never requires production credentials or optional SDK packages.
"""

from __future__ import annotations

import io
import os
from typing import Any

CREDENTIALS_ENV = "GOOGLE_DRIVE_SERVICE_ACCOUNT_JSON"
FOLDER_ENV = "GOOGLE_DRIVE_FOLDER_ID"
SCOPES = ("https://www.googleapis.com/auth/drive.file",)
DEFAULT_MIME_TYPE = "application/octet-stream"
MAX_NAME_LENGTH = 200


def _drive_dependencies() -> tuple[Any, Any, Any]:
    """Import the optional Google SDK pieces only when Drive is actually used."""
    try:
        from google.oauth2 import service_account
        from googleapiclient.discovery import build
        from googleapiclient.http import MediaIoBaseUpload
    except ImportError as exc:  # pragma: no cover - environment dependent
        raise RuntimeError(
            "Google Drive client libraries are not installed on the server"
        ) from exc
    return service_account, build, MediaIoBaseUpload


def _required_env(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise RuntimeError(f"Missing required server configuration: {name}")
    return value


def build_drive_service() -> Any:
    """Authenticate a Drive v3 service with the server-side service account."""
    credentials_path = _required_env(CREDENTIALS_ENV)
    _required_env(FOLDER_ENV)  # fail closed before any Drive API call
    service_account, build, _ = _drive_dependencies()
    credentials = service_account.Credentials.from_service_account_file(
        credentials_path, scopes=list(SCOPES)
    )
    return build("drive", "v3", credentials=credentials, cache_discovery=False)


def safe_filename(name: str | None) -> str:
    """Reduce a client-supplied filename to a plain basename."""
    basename = (name or "attachment").replace("\\", "/").split("/")[-1].strip()
    cleaned = "".join(char for char in basename if char.isprintable())
    return cleaned[:MAX_NAME_LENGTH] or "attachment"


class GoogleDriveStorage:
    """Upload/download opaque attachments in a private team folder.

    ``service`` and ``folder_id`` are injectable so tests can supply a fake
    Drive client; production leaves them unset and they come from the server
    environment. There is intentionally no permission/share method.
    """

    def __init__(
        self,
        service: Any | None = None,
        folder_id: str | None = None,
    ) -> None:
        self._service = service
        self._folder_id = folder_id

    @property
    def folder_id(self) -> str:
        return self._folder_id or os.environ.get(FOLDER_ENV, "").strip()

    @property
    def service(self) -> Any:
        if self._service is None:
            self._service = build_drive_service()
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
        metadata: dict[str, Any] = {"name": safe_filename(name)}
        folder_id = self.folder_id
        if folder_id:
            metadata["parents"] = [folder_id]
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
    "CREDENTIALS_ENV",
    "DEFAULT_MIME_TYPE",
    "FOLDER_ENV",
    "GoogleDriveStorage",
    "build_drive_service",
    "get_drive",
    "safe_filename",
]
