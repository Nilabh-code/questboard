"""Per-team Drive OAuth, private token files and opaque attachment contract.

Every collaborator is offline: the one httpx call and Drive services are
monkeypatched, and all credential strings below are throwaway placeholders.
"""

import base64
import hashlib
import hmac
import os
import sys
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import parse_qs, urlparse

import jwt
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

BACKEND = Path(__file__).resolve().parents[1]
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from app import drive_oauth as oauth  # noqa: E402
from app.config import settings  # noqa: E402
from app.routers import attachments as attachments_module  # noqa: E402
from app.routers import include_routers  # noqa: E402

TEAM = "drive-team"
USER = "owner"
VOLUNTEER = "volunteer"
SECRET = settings.jwt_secret
CLIENT_ID = "unit-test-oauth-client-id"
CLIENT_SECRET = "unit-test-oauth-client-secret"
REDIRECT = "https://app.example.test/questboard/api/drive/oauth/callback"
REFRESH = "unit-test-refresh-token"
SCOPE = "https://www.googleapis.com/auth/drive"
FILE_ID = "unit-test-file-id"
FOLDER = "unit-test-folder-id"
PAYLOAD = b"assignment bytes"


class FakeResponse:
    def __init__(self, payload):
        self._payload = payload

    def raise_for_status(self):
        return None

    def json(self):
        return self._payload


@pytest.fixture
def token_response(monkeypatch):
    """The only httpx call in the callback flow; no network is touched."""
    captured = {}

    def fake_post(url, data=None, timeout=None, **kwargs):
        captured.update({"url": url, "data": dict(data or {}), "timeout": timeout})
        id_token = jwt.encode({"email": "owner@example.com"}, "unit-test-id-token-key", algorithm="HS256")
        return FakeResponse(
            {
                "access_token": "short-lived-access-token",
                "refresh_token": REFRESH,
                "id_token": id_token,
                "scope": SCOPE,
            }
        )

    monkeypatch.setattr(oauth.httpx, "post", fake_post)
    return captured


@pytest.fixture
def app(client):
    application = FastAPI()
    include_routers(application)
    application.state.client = client
    application.state.settings = SimpleNamespace(
        jwt_secret=SECRET,
        google_client_id="sign-in-only-client-id",
        drive_oauth_redirect_uri=REDIRECT,
    )
    return application


@pytest.fixture
def app_without_redirect(client):
    """No configured callback: the URI must come from the incoming request."""
    application = FastAPI()
    include_routers(application)
    application.state.client = client
    application.state.settings = SimpleNamespace(
        jwt_secret=SECRET,
        drive_oauth_redirect_uri=None,
    )
    return application


@pytest.fixture
def seeded(client):
    for user_id in (USER, VOLUNTEER):
        client.table("users").insert({"id": user_id, "email": f"{user_id}@example.com"}).execute()
    client.table("teams").insert(
        {"id": TEAM, "name": "Drive team", "drive_status": "not_connected"}
    ).execute()
    client.table("roles").insert(
        {"id": "owner-role", "team_id": TEAM, "name": "Owner", "powers": ["admin"], "is_owner": True}
    ).execute()
    client.table("roles").insert(
        {"id": "volunteer-role", "team_id": TEAM, "name": "Volunteer", "powers": [], "is_owner": False}
    ).execute()
    for user_id, role_id in ((USER, "owner-role"), (VOLUNTEER, "volunteer-role")):
        client.table("memberships").insert(
            {"team_id": TEAM, "user_id": user_id, "role_id": role_id, "status": "active"}
        ).execute()
    oauth.set_team_client(TEAM, CLIENT_ID, CLIENT_SECRET, REDIRECT)
    return client


def _headers(user_id):
    token = jwt.encode({"sub": user_id, "email": f"{user_id}@example.com"}, SECRET, algorithm="HS256")
    return {"Authorization": f"Bearer {token}"}


def _connect(app, user=USER):
    return TestClient(app).post(f"/api/teams/{TEAM}/drive/connect", headers=_headers(user))


def _state_from(url):
    return parse_qs(urlparse(url).query)["state"][0]


# --- folder link extraction -------------------------------------------------


@pytest.mark.parametrize(
    "raw",
    [
        FOLDER,
        f"https://drive.google.com/drive/folders/{FOLDER}",
        f"https://drive.google.com/drive/u/1/folders/{FOLDER}?usp=sharing",
        f"https://drive.google.com/open?id={FOLDER}",
        f"  https://drive.google.com/drive/folders/{FOLDER}/  ",
    ],
)
def test_folder_link_extraction_accepts_raw_id_and_drive_links(raw):
    assert oauth.extract_drive_folder_id(raw) == FOLDER


@pytest.mark.parametrize(
    "raw",
    [None, "", "   ", "https://example.com/drive/folders/abc", "https://drive.google.com/file/d/abc/view", "bad id", "a/b"],
)
def test_folder_link_extraction_rejects_non_folder_values(raw):
    with pytest.raises(ValueError):
        oauth.extract_drive_folder_id(raw)


def test_team_creation_requires_both_drive_client_fields(app, seeded):
    api = TestClient(app)
    seeded.table("users").insert(
        {"id": "new-owner", "email": "new-owner@example.com", "name": "New owner"}
    ).execute()
    for body in (
        {"name": "Missing secret", "drive_client_id": CLIENT_ID},
        {"name": "Missing id", "drive_client_secret": CLIENT_SECRET},
        {"name": "Empty", "drive_client_id": "", "drive_client_secret": CLIENT_SECRET},
    ):
        assert api.post("/api/teams", headers=_headers("new-owner"), json=body).status_code == 422


def test_team_creation_rejects_whitespace_credentials_without_side_effects(
    app, client, tmp_path, monkeypatch
):
    """Whitespace credentials must be a 422, not a 500 with an orphan team."""
    root = tmp_path / "whitespace-tokens"
    monkeypatch.setenv("QB_DRIVE_TOKEN_DIR", str(root))
    client.table("users").insert(
        {"id": "whitespace-owner", "email": "whitespace-owner@example.com"}
    ).execute()
    bodies = (
        {"name": "Blank id", "drive_client_id": "   ", "drive_client_secret": CLIENT_SECRET},
        {"name": "Blank secret", "drive_client_id": CLIENT_ID, "drive_client_secret": "\t\n "},
        {"name": "Both blank", "drive_client_id": "  ", "drive_client_secret": "  "},
    )
    for body in bodies:
        response = TestClient(app).post(
            "/api/teams", headers=_headers("whitespace-owner"), json=body
        )
        assert response.status_code == 422, response.text
    assert client.table("teams").select().execute()["data"] == []
    assert not root.exists() or list(root.rglob("*")) == []


def test_team_creation_writes_client_file_and_never_a_folder(app, seeded):
    seeded.table("users").insert(
        {"id": "new-owner", "email": "new-owner@example.com", "name": "New owner"}
    ).execute()
    response = TestClient(app).post(
        "/api/teams",
        headers=_headers("new-owner"),
        json={
            "name": "Folder team",
            "drive_client_id": CLIENT_ID,
            "drive_client_secret": CLIENT_SECRET,
            "drive_folder_id": f"https://drive.google.com/drive/folders/{FOLDER}?usp=sharing",
        },
    )
    assert response.status_code == 201, response.text
    assert CLIENT_SECRET not in response.text
    assert "drive_folder_id" not in response.json()
    team_id = response.json()["team_id"]
    row = seeded.table("teams").select("*").eq("id", team_id).execute()["data"][0]
    assert row["drive_folder_id"] is None
    assert row["drive_status"] == "not_connected"
    assert oauth.team_client(team_id)["client_id"] == CLIENT_ID
    assert oauth.team_client(team_id)["client_secret"] == CLIENT_SECRET


# --- signed state -----------------------------------------------------------


def test_signed_state_is_bound_to_team_user_and_single_use(client):
    state = oauth.issue_state(client, SECRET, TEAM, USER)
    assert oauth.verify_state(client, SECRET, state)["team_id"] == TEAM
    payload = oauth.consume_state(client, SECRET, state)
    assert payload is not None
    assert (payload["team_id"], payload["user_id"]) == (TEAM, USER)
    assert oauth.consume_state(client, SECRET, state) is None  # replay is rejected


def test_tampered_state_is_rejected(client):
    state = oauth.issue_state(client, SECRET, TEAM, USER)
    encoded, signature = state.split(".")
    altered = base64.urlsafe_b64encode(b'{"team_id":"other"}').decode().rstrip("=")
    assert oauth.consume_state(client, SECRET, f"{altered}.{signature}") is None
    bad_sig = ("a" if signature[0] != "a" else "b") + signature[1:]
    assert oauth.consume_state(client, SECRET, f"{encoded}.{bad_sig}") is None
    assert oauth.consume_state(client, "another-secret", state) is None


def test_expired_state_is_rejected(client, monkeypatch):
    now = [1_700_000_000.0]
    monkeypatch.setattr(oauth.time, "time", lambda: now[0])
    state = oauth.issue_state(client, SECRET, TEAM, USER)
    now[0] += oauth.STATE_TTL_SECONDS + 1
    assert oauth.consume_state(client, SECRET, state) is None


def test_state_hmac_uses_sha256_derived_key_with_a_short_secret(client):
    short = "x"  # shorter than 32 bytes: derivation must supply the key length
    state = oauth.issue_state(client, short, TEAM, USER)
    encoded, signature = state.split(".")
    derived = hmac.new(
        hashlib.sha256(short.encode("utf-8")).digest(), encoded.encode("ascii"), hashlib.sha256
    ).digest()
    raw = hmac.new(short.encode("utf-8"), encoded.encode("ascii"), hashlib.sha256).digest()
    assert signature == oauth._b64u(derived)
    assert signature != oauth._b64u(raw)
    assert oauth.consume_state(client, short, f"{encoded}.{oauth._b64u(raw)}") is None
    payload = oauth.consume_state(client, short, state)
    assert payload is not None
    assert (payload["team_id"], payload["user_id"]) == (TEAM, USER)


def test_timestamp_helper_is_a_real_iso_string():
    stamp = oauth.timestamp_iso()
    assert isinstance(stamp, str) and "now()" not in stamp
    parsed = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    assert parsed.tzinfo is not None


# --- HTTP endpoints ---------------------------------------------------------


def test_defaults_return_only_redirect_uri(app):
    response = TestClient(app).get("/api/drive/oauth/defaults")
    assert response.status_code == 200
    assert response.json() == {"redirect_uri": REDIRECT}


def test_redirect_uri_is_derived_from_request_when_unset(app_without_redirect, seeded, token_response):
    derived = "http://testserver/api/drive/oauth/callback"
    api = TestClient(app_without_redirect)
    assert api.get("/api/drive/oauth/defaults").json() == {"redirect_uri": derived}

    connect = api.post(f"/api/teams/{TEAM}/drive/connect", headers=_headers(USER))
    assert connect.status_code == 200, connect.text
    assert connect.json()["redirect_uri"] == derived
    query = parse_qs(urlparse(connect.json()["authorize_url"]).query)
    assert query["redirect_uri"] == [derived]

    state = _state_from(connect.json()["authorize_url"])
    callback = api.get(
        "/api/drive/oauth/callback",
        params={"code": "one-time-code", "state": state},
        follow_redirects=False,
    )
    assert callback.status_code == 302
    assert callback.headers["location"] == "/create-team?drive=connected"
    assert token_response["data"]["redirect_uri"] == derived


def test_derived_redirect_uses_request_host_and_root_path(app_without_redirect, seeded, token_response):
    api = TestClient(app_without_redirect)
    hosted = api.get("/api/drive/oauth/defaults", headers={"Host": "qa.example"})
    assert hosted.json() == {"redirect_uri": "http://qa.example/api/drive/oauth/callback"}

    mounted = TestClient(app_without_redirect, root_path="/questboard")
    assert mounted.get("/api/drive/oauth/defaults").json() == {
        "redirect_uri": "http://testserver/questboard/api/drive/oauth/callback"
    }
    state = _state_from(
        mounted.post(f"/api/teams/{TEAM}/drive/connect", headers=_headers(USER)).json()["authorize_url"]
    )
    callback = mounted.get(
        "/api/drive/oauth/callback",
        params={"code": "one-time-code", "state": state},
        follow_redirects=False,
    )
    assert callback.headers["location"] == "/questboard/create-team?drive=connected"
    assert token_response["data"]["redirect_uri"].endswith("/questboard/api/drive/oauth/callback")


def test_connect_is_owner_only_and_uses_only_the_team_client(app, seeded):
    denied = _connect(app, VOLUNTEER)
    assert denied.status_code == 403

    response = _connect(app)
    assert response.status_code == 200, response.text
    body = response.json()
    assert set(body) == {"authorize_url", "redirect_uri"}
    assert body["redirect_uri"] == REDIRECT
    query = parse_qs(urlparse(body["authorize_url"]).query)
    assert query["client_id"] == [CLIENT_ID]
    assert query["redirect_uri"] == [REDIRECT]
    assert query["scope"] == [SCOPE]
    assert query["access_type"] == ["offline"]
    assert query["prompt"] == ["consent"]
    for value in (CLIENT_SECRET, REFRESH, "sign-in-only-client-id"):
        assert value not in response.text


def test_connect_without_a_team_client_fails_closed(app, seeded, tmp_path):
    os.remove(tmp_path / ".tokens" / "teams" / TEAM / "oauth_client.json")
    response = _connect(app)
    assert response.status_code == 409
    assert "complete team creation" in response.json()["detail"].lower()


def test_status_never_exposes_identifiers(app, seeded):
    api = TestClient(app)
    denied = api.get(f"/api/teams/{TEAM}/drive/status", headers=_headers(VOLUNTEER))
    assert denied.status_code == 403

    before = api.get("/api/drive/status", headers=_headers(USER)).json()
    assert before == {"connected": False, "status": "reconnect"}
    assert api.post(f"/api/teams/{TEAM}/drive/connect", headers=_headers(USER)).status_code == 200
    after = api.get(f"/api/teams/{TEAM}/drive/status", headers=_headers(USER))
    assert after.status_code == 200
    assert after.json() == {"connected": False, "status": "reconnect"}
    for value in (REFRESH, CLIENT_SECRET, FOLDER, "owner@example.com"):
        assert value not in after.text


def test_callback_exchanges_code_with_team_client_and_writes_private_token(app, seeded, token_response):
    api = TestClient(app)
    connect = api.post(f"/api/teams/{TEAM}/drive/connect", headers=_headers(USER))
    state = _state_from(connect.json()["authorize_url"])

    response = api.get(
        "/api/drive/oauth/callback",
        params={"code": "one-time-code", "state": state},
        follow_redirects=False,
    )
    assert response.status_code == 302
    assert response.headers["location"] == "/questboard/create-team?drive=connected"
    for value in (REFRESH, CLIENT_SECRET, state, "one-time-code", "owner@example.com"):
        assert value not in response.headers["location"]

    token = oauth.read_team_token(TEAM)
    assert token["refresh_token"] == REFRESH
    assert token["email"] == "owner@example.com"
    assert token["scope"] == SCOPE
    assert token_response["data"]["code"] == "one-time-code"
    assert token_response["data"]["client_id"] == CLIENT_ID
    assert token_response["data"]["client_secret"] == CLIENT_SECRET
    assert token_response["data"]["redirect_uri"] == REDIRECT
    assert seeded.table("team_drive_connections").select("*").execute()["data"] == []
    team_row = seeded.table("teams").select("*").eq("id", TEAM).execute()["data"][0]
    assert team_row["drive_status"] == "connected"
    assert isinstance(team_row["drive_connected_at"], str)
    assert "now()" not in team_row["drive_connected_at"]


def test_callback_rejects_state_replay_and_missing_code(app, seeded, token_response):
    api = TestClient(app)
    state = _state_from(api.post(f"/api/teams/{TEAM}/drive/connect", headers=_headers(USER)).json()["authorize_url"])
    assert api.get(
        "/api/drive/oauth/callback", params={"code": "c", "state": state}, follow_redirects=False
    ).status_code == 302
    replay = api.get(
        "/api/drive/oauth/callback", params={"code": "c", "state": state}, follow_redirects=False
    )
    assert replay.status_code == 302
    assert replay.headers["location"] == "/questboard/create-team?drive=error&reason=invalid_state"
    missing = api.get("/api/drive/oauth/callback", params={"state": state}, follow_redirects=False)
    assert "drive=error" in missing.headers["location"]
    assert oauth.read_team_token(TEAM)["refresh_token"] == REFRESH


def test_folder_endpoint_is_admin_only_validates_and_reports_coarse_status(app, seeded):
    api = TestClient(app)
    url = f"/api/teams/{TEAM}/drive/folder"
    assert api.post(url, headers=_headers(VOLUNTEER), json={"drive_folder_id": FOLDER}).status_code == 403
    assert api.post(url, headers=_headers(USER), json={"drive_folder_id": "https://example.com/x"}).status_code == 422
    response = api.post(
        url, headers=_headers(USER), json={"drive_folder_id": f"https://drive.google.com/drive/folders/{FOLDER}"}
    )
    assert response.status_code == 200, response.text
    assert response.json() == {"connected": False, "status": "reconnect"}
    row = seeded.table("teams").select("*").eq("id", TEAM).execute()["data"][0]
    assert row["drive_folder_id"] == FOLDER
    assert FOLDER not in response.text


# --- upload gating ----------------------------------------------------------


class NoCallDrive:
    def upload(self, *args, **kwargs):
        raise AssertionError("Drive must not be touched without a connection")

    def download(self, *args, **kwargs):
        raise AssertionError("Drive must not be touched without a connection")


def _post_file(app, user=USER):
    return TestClient(app).post(
        "/api/attachments",
        headers=_headers(user),
        files={"file": ("a.pdf", PAYLOAD, "application/pdf")},
    )


def test_upload_is_blocked_when_team_has_no_folder(app, seeded, monkeypatch):
    monkeypatch.setattr(attachments_module, "get_drive", lambda: NoCallDrive())
    response = _post_file(app)
    assert response.status_code == 409
    assert "reconnect" in response.json()["detail"].lower()
    assert seeded.table("attachments").select("*").execute()["data"] == []


def test_upload_is_blocked_when_team_has_no_token(app, seeded, monkeypatch):
    seeded.table("teams").update({"drive_folder_id": FOLDER}).eq("id", TEAM).execute()
    monkeypatch.setattr(attachments_module, "get_drive", lambda: NoCallDrive())
    assert _post_file(app).status_code == 409


class RecordingDrive:
    def __init__(self):
        self.bound = None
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


def test_upload_binds_all_team_credentials_and_stays_opaque(app, seeded, monkeypatch, token_response):
    drive = RecordingDrive()
    monkeypatch.setattr(attachments_module, "get_drive", lambda: drive)
    api = TestClient(app)
    seeded.table("teams").update({"drive_folder_id": FOLDER}).eq("id", TEAM).execute()
    state = _state_from(api.post(f"/api/teams/{TEAM}/drive/connect", headers=_headers(USER)).json()["authorize_url"])
    assert api.get(
        "/api/drive/oauth/callback", params={"code": "c", "state": state}, follow_redirects=False
    ).status_code == 302

    assert api.get("/api/drive/status", headers=_headers(USER)).json() == {
        "connected": True,
        "status": "ok",
    }
    response = _post_file(app)
    assert response.status_code == 201, response.text
    assert set(response.json()) == {"token", "name", "mime_type", "url"}
    assert response.json()["url"] == f"/api/attachments/{response.json()['token']}"
    assert drive.bound == (REFRESH, FOLDER, CLIENT_ID, CLIENT_SECRET)
    assert drive.uploads == [("a.pdf", "application/pdf", PAYLOAD, TEAM)]
    for value in (REFRESH, CLIENT_SECRET, FILE_ID, FOLDER):
        assert value not in response.text

    proxied = api.get(response.json()["url"], headers=_headers(USER))
    assert proxied.status_code == 200
    assert proxied.content == PAYLOAD
    assert drive.downloads == [FILE_ID]


# --- migration contract -----------------------------------------------------


def test_issue2_migration_is_idempotent_and_deny_all():
    sql = (BACKEND / "supabase" / "migrations" / "0004_issue2_drive_guide.sql").read_text(encoding="utf-8").lower()
    assert "alter table public.teams add column if not exists drive_folder_id text;" in sql
    assert "alter table public.teams add column if not exists drive_status text not null default 'not_connected';" in sql
    for table in ("team_drive_connections", "team_guides", "oauth_states"):
        assert f"create table if not exists public.{table}" in sql
        assert f"alter table public.{table} enable row level security;" in sql
        assert f"create policy {table}_no_direct_access" in sql
    assert "encrypted_refresh_token text not null" in sql
    assert "attachment_token text not null" in sql
    assert "using (false) with check (false)" in sql
    assert sql.count("using (false) with check (false)") >= 3
    assert "create index if not exists" in sql
