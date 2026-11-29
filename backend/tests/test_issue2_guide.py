"""Guide publishing/status/read contract (issue #2).

Guides are stored as ordinary private attachments and exposed only through the
opaque /api/attachments/<token> proxy; raw Drive URLs or ids never appear.
"""

import sys
from datetime import datetime
from pathlib import Path

import jwt
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

BACKEND = Path(__file__).resolve().parents[1]
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from app.config import settings  # noqa: E402
from app.drive_oauth import save_team_token, set_team_client  # noqa: E402
from app.routers import attachments as attachments_module  # noqa: E402
from app.routers import guide as guide_module  # noqa: E402
from app.routers import include_routers  # noqa: E402

TEAM = "guide-team"
FILE_ID = "guide-drive-file-id"
FOLDER_ID = "guide-private-folder-id"
PAYLOAD = b"volunteer guide bytes"
LEAKS = (FILE_ID, FOLDER_ID, "drive.google.com", "https://", "refresh")


class FakeDrive:
    def __init__(self):
        self.uploads = []
        self.downloads = []

    def for_team(self, refresh_token, folder_id, client_id, client_secret):
        self.bound = (refresh_token, folder_id, client_id, client_secret)
        return self

    def upload(self, name, mime_type, data, team_id=None):
        self.uploads.append((name, mime_type, data, team_id))
        return FILE_ID

    def download(self, file_id):
        self.downloads.append(file_id)
        return PAYLOAD


@pytest.fixture
def drive(monkeypatch):
    fake = FakeDrive()
    monkeypatch.setattr(guide_module, "get_drive", lambda: fake)
    monkeypatch.setattr(attachments_module, "get_drive", lambda: fake)
    return fake


@pytest.fixture
def api(client, drive):
    for user_id in ("owner", "volunteer"):
        client.table("users").insert({"id": user_id, "email": f"{user_id}@example.com"}).execute()
    client.table("roles").insert(
        {"id": "owner-role", "team_id": TEAM, "name": "Owner", "powers": ["admin"], "is_owner": True}
    ).execute()
    client.table("roles").insert(
        {"id": "volunteer-role", "team_id": TEAM, "name": "Volunteer", "powers": [], "is_owner": False}
    ).execute()
    for user_id, role_id in (("owner", "owner-role"), ("volunteer", "volunteer-role")):
        client.table("memberships").insert(
            {"team_id": TEAM, "user_id": user_id, "role_id": role_id, "status": "active"}
        ).execute()
    client.table("teams").insert(
        {"id": TEAM, "name": "Guide team", "drive_status": "connected", "drive_folder_id": FOLDER_ID}
    ).execute()
    set_team_client(TEAM, "unit-test-guide-client-id", "unit-test-guide-client-secret")
    save_team_token(
        TEAM,
        {
            "refresh_token": "guide-test-refresh-token",
            "scope": "https://www.googleapis.com/auth/drive",
            "email": "owner@example.com",
        },
    )
    app = FastAPI()
    include_routers(app)
    app.state.client = client
    return TestClient(app)


def _headers(user_id):
    token = jwt.encode({"sub": user_id, "email": f"{user_id}@example.com"}, settings.jwt_secret, algorithm="HS256")
    return {"Authorization": f"Bearer {token}"}


def _publish(api, user="owner", filename="guide.pdf"):
    return api.post(
        "/api/guide/publish",
        headers=_headers(user),
        files={"file": (filename, PAYLOAD, "application/pdf")},
    )


def test_guide_status_is_frozen_shape_and_reflects_publication(api):
    before = api.get("/api/guide/status", headers=_headers("owner"))
    assert before.status_code == 200
    assert before.json() == {"published": False, "can_publish": True}

    published = _publish(api)
    assert published.status_code == 201, published.text
    after = api.get("/api/guide/status", headers=_headers("owner")).json()
    assert after == {"published": True, "can_publish": True}


def test_volunteer_can_read_guide_but_cannot_publish(api, drive):
    assert api.get("/api/guide/status", headers=_headers("volunteer")).json() == {
        "published": False,
        "can_publish": False,
    }
    denied = _publish(api, "volunteer")
    assert denied.status_code == 403
    assert drive.uploads == []

    published = _publish(api)
    assert published.status_code == 201
    body = published.json()
    assert set(body) == {"token", "name", "mime_type", "url"}
    assert body["url"] == f"/api/attachments/{body['token']}"
    for value in LEAKS:
        assert value not in published.text, f"leaked {value} in publish response"

    guide = api.get("/api/guide", headers=_headers("volunteer"))
    assert guide.status_code == 200
    assert guide.json() == body
    for value in LEAKS:
        assert value not in guide.text, f"leaked {value} in guide response"


def test_guide_is_backed_by_team_guides_and_proxy_download(api, client, drive):
    token = _publish(api).json()["token"]
    rows = client.table("team_guides").select("*").eq("team_id", TEAM).execute()["data"]
    assert len(rows) == 1
    assert rows[0]["attachment_token"] == token
    assert rows[0]["published_by"] == "owner"
    attachments = client.table("attachments").select("*").eq("token", token).execute()["data"]
    assert attachments[0]["drive_file_id"] == FILE_ID  # never returned to the UI

    proxied = api.get(body_url(token), headers=_headers("volunteer"))
    assert proxied.status_code == 200
    assert proxied.content == PAYLOAD
    assert drive.downloads == [FILE_ID]


def body_url(token):
    return f"/api/attachments/{token}"


def test_guide_publish_stores_a_real_timestamp_not_sql_now(api, client):
    assert _publish(api).status_code == 201
    rows = client.table("team_guides").select("*").eq("team_id", TEAM).execute()["data"]
    stamp = rows[0]["updated_at"]
    assert isinstance(stamp, str) and "now()" not in stamp
    assert datetime.fromisoformat(stamp.replace("Z", "+00:00")).tzinfo is not None


def test_get_guide_returns_404_until_published(api):
    response = api.get("/api/guide", headers=_headers("volunteer"))
    assert response.status_code == 404


def test_guide_endpoints_require_authentication(api, drive):
    assert api.get("/api/guide").status_code == 401
    assert api.get("/api/guide/status").status_code == 401
    assert api.post("/api/guide/publish", files={"file": ("g.pdf", PAYLOAD)}).status_code == 401
    assert drive.uploads == []
