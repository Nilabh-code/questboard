"""Attachment upload, proxy and Drive-adapter tests.

No real Drive client, credentials or network access: the router's Drive factory
and the adapter's google dependencies are monkeypatched in every test.
"""

import sys
from pathlib import Path

import jwt
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

# Allow ``python -m pytest backend/tests/test_attachments.py`` from the repo root.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import storage as storage_module  # noqa: E402
from app.config import settings  # noqa: E402
from app.drive_oauth import SCOPE, encrypt_token  # noqa: E402
from app.routers import attachments as attachments_router  # noqa: E402
from app.routers import include_routers  # noqa: E402

TEAM_A = "team-a"
TEAM_B = "team-b"
FOLDER_ID = "private-team-folder"
FILE_ID = "drive-file-secret-id"
PAYLOAD = b"homework-bytes"
FORBIDDEN = (FILE_ID, FOLDER_ID, "drive.google.com", "https://", "drive/files")


class FakeDrive:
    """Router-facing Drive stand-in: never exposes real identifiers to users."""

    def __init__(self) -> None:
        self.uploads: list[dict] = []
        self.downloads: list[str] = []

    def upload(self, name, mime_type, data, team_id=None) -> str:
        self.uploads.append(
            {"name": name, "mime_type": mime_type, "data": data, "team_id": team_id}
        )
        return FILE_ID

    def download(self, file_id: str) -> bytes:
        self.downloads.append(file_id)
        return PAYLOAD


@pytest.fixture
def drive(monkeypatch):
    fake = FakeDrive()
    monkeypatch.setattr(attachments_router, "get_drive", lambda: fake)
    return fake


@pytest.fixture
def seeded(client):
    for user_id, email in (
        ("admin", "admin@example.com"),
        ("teacher", "teacher@example.com"),
        ("student", "student@example.com"),
        ("pending", "pending@example.com"),
        ("outsider", "outsider@example.com"),
    ):
        client.table("users").insert(
            {"id": user_id, "email": email, "name": user_id}
        ).execute()

    client.table("teams").insert(
        {"id": TEAM_A, "name": "Team A", "drive_folder_id": FOLDER_ID, "drive_status": "connected"}
    ).execute()
    client.table("team_drive_connections").insert(
        {
            "team_id": TEAM_A,
            "encrypted_refresh_token": encrypt_token("unit-test-refresh-token", settings.jwt_secret),
            "scope": SCOPE,
            "email": "admin@example.com",
            "connected_by": "admin",
        }
    ).execute()

    for role_id, team_id, powers, owner in (
        ("role-admin", TEAM_A, ["admin"], True),
        ("role-teacher", TEAM_A, ["teacher"], False),
        ("role-student", TEAM_A, [], False),
        ("role-outsider", TEAM_B, [], False),
    ):
        client.table("roles").insert(
            {
                "id": role_id,
                "team_id": team_id,
                "name": role_id,
                "powers": powers,
                "is_owner": owner,
            }
        ).execute()

    for user_id, team_id, role_id, status in (
        ("admin", TEAM_A, "role-admin", "active"),
        ("teacher", TEAM_A, "role-teacher", "active"),
        ("student", TEAM_A, "role-student", "active"),
        ("pending", TEAM_A, "role-student", "pending"),
        ("outsider", TEAM_B, "role-outsider", "active"),
    ):
        client.table("memberships").insert(
            {
                "team_id": team_id,
                "user_id": user_id,
                "role_id": role_id,
                "status": status,
            }
        ).execute()
    return client


@pytest.fixture
def api(seeded, drive):
    app = FastAPI()
    include_routers(app)  # verifies the router is mounted by the shared helper
    app.state.client = seeded
    return TestClient(app)


def auth(user_id: str) -> dict[str, str]:
    jwt_token = jwt.encode(
        {"sub": user_id, "email": f"{user_id}@example.com", "role": "authenticated"},
        settings.jwt_secret,
        algorithm="HS256",
    )
    return {"Authorization": f"Bearer {jwt_token}"}


def post_file(api, user_id="student", team_id=None, filename="report.pdf"):
    data = {} if team_id is None else {"team_id": team_id}
    return api.post(
        "/api/attachments",
        headers=auth(user_id),
        files={"file": (filename, PAYLOAD, "application/pdf")},
        data=data,
    )


def stored_token(api, user_id="student", team_id=None, filename="report.pdf") -> str:
    response = post_file(api, user_id, team_id, filename)
    assert response.status_code == 201, response.text
    return response.json()["token"]


def assert_opaque(response_text: str) -> None:
    for value in FORBIDDEN:
        assert value not in response_text, f"leaked {value!r} to a student client"


def test_student_upload_returns_only_opaque_reference(client, api, drive):
    response = post_file(api, "student")
    assert response.status_code == 201
    body = response.json()
    assert set(body) == {"token", "name", "mime_type", "url"}
    assert body["name"] == "report.pdf"
    assert body["mime_type"] == "application/pdf"
    assert body["url"] == f"/api/attachments/{body['token']}"
    assert body["token"] and "/" not in body["token"]
    assert_opaque(response.text)

    rows = client.table("attachments").select("*").eq("token", body["token"]).execute()["data"]
    assert len(rows) == 1
    row = rows[0]
    assert row["team_id"] == TEAM_A
    assert row["uploaded_by"] == "student"
    assert row["drive_file_id"] == FILE_ID  # server-side only
    assert "uploader_id" not in row  # router writes the union schema's uploaded_by
    assert "storage_path" not in row
    assert drive.uploads[0]["data"] == PAYLOAD
    assert drive.uploads[0]["team_id"] == TEAM_A


def test_upload_sanitizes_client_filename(api, drive):
    response = post_file(api, "student", filename="../../private/report.pdf")
    assert response.status_code == 201
    assert response.json()["name"] == "report.pdf"
    assert_opaque(response.text)


def test_non_member_gets_404_and_never_touches_drive(api, drive):
    token = stored_token(api)
    response = api.get(f"/api/attachments/{token}", headers=auth("outsider"))
    assert response.status_code == 404
    assert_opaque(response.text)
    assert drive.downloads == []


def test_unknown_token_gets_404(api, drive):
    response = api.get("/api/attachments/no-such-token", headers=auth("student"))
    assert response.status_code == 404
    assert_opaque(response.text)
    assert drive.downloads == []


def test_team_member_can_download_bytes_through_proxy(api, drive):
    token = stored_token(api)
    response = api.get(f"/api/attachments/{token}", headers=auth("student"))
    assert response.status_code == 200
    assert response.content == PAYLOAD
    assert response.headers["content-type"] == "application/pdf"
    assert response.headers.get("cache-control") == "no-store"
    assert_opaque(str(dict(response.headers)))
    assert drive.downloads == [FILE_ID]


@pytest.mark.parametrize(
    "user_id,expected",
    [("admin", 200), ("teacher", 200), ("student", 403), ("outsider", 404)],
)
def test_metadata_is_admin_teacher_only_and_id_free(api, drive, user_id, expected):
    token = stored_token(api)
    response = api.get(f"/api/attachments/{token}/meta", headers=auth(user_id))
    assert response.status_code == expected
    assert_opaque(response.text)
    if expected == 200:
        assert set(response.json()) == {"name", "mime_type", "size"}
        assert response.json()["name"] == "report.pdf"
        assert response.json()["size"] == len(PAYLOAD)
    assert drive.downloads == []


def test_cross_team_upload_is_rejected(api, drive):
    response = post_file(api, "student", team_id=TEAM_B)
    assert response.status_code == 403
    assert_opaque(response.text)
    assert drive.uploads == []


def test_pending_member_cannot_upload(api, drive):
    response = post_file(api, "pending")
    assert response.status_code == 403
    assert_opaque(response.text)
    assert drive.uploads == []


def test_unauthenticated_upload_and_download_are_401(api, drive):
    assert api.post("/api/attachments", files={"file": ("a.pdf", PAYLOAD)}).status_code == 401
    assert api.get("/api/attachments/anything").status_code == 401
    assert drive.uploads == [] and drive.downloads == []


class _FakeExec:
    def __init__(self, value) -> None:
        self._value = value

    def execute(self):
        return self._value


class _FakeFiles:
    def __init__(self) -> None:
        self.create_kwargs = None
        self.get_media_id = None

    def create(self, **kwargs):
        self.create_kwargs = kwargs
        return _FakeExec({"id": FILE_ID})

    def get_media(self, fileId):
        self.get_media_id = fileId
        return _FakeExec(PAYLOAD)


class _FakeDriveService:
    """Only files(): a storage adapter must never gain a permissions() handle."""

    def __init__(self) -> None:
        self.files_resource = _FakeFiles()
        self.calls = 0

    def files(self):
        self.calls += 1
        return self.files_resource


class _FakeMediaUpload:
    def __init__(self, handle, mimetype=None, resumable=None) -> None:
        self.data = handle.read()
        self.mimetype = mimetype
        self.resumable = resumable


def test_storage_uploads_to_private_folder_without_sharing(monkeypatch):
    monkeypatch.setattr(
        storage_module,
        "_drive_dependencies",
        lambda: (object(), object(), _FakeMediaUpload),
    )
    service = _FakeDriveService()
    storage = storage_module.GoogleDriveStorage(service=service, folder_id=FOLDER_ID)

    assert storage.upload("report.pdf", "application/pdf", PAYLOAD, team_id=TEAM_A) == FILE_ID
    kwargs = service.files_resource.create_kwargs
    assert kwargs["body"] == {"name": "report.pdf", "parents": [FOLDER_ID]}
    assert kwargs["fields"] == "id"
    assert kwargs["media_body"].data == PAYLOAD
    assert kwargs["media_body"].mimetype == "application/pdf"
    assert not hasattr(service, "permissions")  # no share dialog / public link
    assert storage.download(FILE_ID) == PAYLOAD
    assert service.files_resource.get_media_id == FILE_ID


def test_drive_credentials_are_read_from_server_env_only(monkeypatch):
    monkeypatch.setenv(storage_module.CLIENT_ID_ENV, "test-oauth-client-id")
    monkeypatch.setenv(storage_module.CLIENT_SECRET_ENV, "test-oauth-client-secret")
    seen = {}

    class _Credentials:
        def __init__(self, **kwargs):
            seen["credentials"] = kwargs

    def fake_build(service, version, credentials=None, cache_discovery=None):
        seen["built_credentials"] = credentials
        seen["build"] = (service, version, credentials, cache_discovery)
        return "drive-service"

    monkeypatch.setattr(
        storage_module,
        "_drive_dependencies",
        lambda: (_Credentials, fake_build, _FakeMediaUpload),
    )
    assert storage_module.build_drive_service("test-team-refresh-token") == "drive-service"
    credentials = seen["credentials"]
    assert credentials["refresh_token"] == "test-team-refresh-token"
    assert credentials["client_id"] == "test-oauth-client-id"
    assert credentials["client_secret"] == "test-oauth-client-secret"
    assert SCOPE in credentials["scopes"]  # full Drive scope, never drive.file
    assert seen["build"] == ("drive", "v3", seen["built_credentials"], False)


def test_missing_drive_configuration_fails_closed(monkeypatch):
    monkeypatch.delenv(storage_module.CLIENT_ID_ENV, raising=False)
    monkeypatch.delenv(storage_module.CLIENT_SECRET_ENV, raising=False)
    with pytest.raises(RuntimeError):
        storage_module.build_drive_service("test-team-refresh-token")
    with pytest.raises(RuntimeError):
        storage_module.build_drive_service("")
