"""End-to-end demo flow: fake login, create team, read team, join by code."""

from fastapi.testclient import TestClient

from app import security
from app.demo_store import DemoStore
from app.main import create_app


def _token(client: TestClient, user_id: str) -> str:
    response = client.post(
        "/api/auth/login", json={"user_id": user_id, "password": "demo1234"}
    )
    assert response.status_code == 200, response.text
    return response.json()["access_token"]


def test_demo_login_create_team_and_join(tmp_path, monkeypatch):
    monkeypatch.setattr(security.settings, "demo_mode", True)
    store = DemoStore(tmp_path / "flow.db")
    client = TestClient(create_app(override_client=store))

    admin_token = _token(client, "admin@questboard.demo")
    headers = {"Authorization": "Bearer " + admin_token}

    created = client.post(
        "/api/teams",
        json={"name": "Demo Team", "preset": "ecology", "colour": "#E4572E"},
        headers=headers,
    )
    assert created.status_code == 201, created.text
    code = created.json()["code"]

    mine = client.get("/api/teams/mine", headers=headers)
    assert mine.status_code == 200, mine.text
    assert mine.json()[0]["code"] == code

    member_token = _token(client, "member@questboard.demo")
    joined = client.post(
        "/api/teams/join",
        json={"code": code},
        headers={"Authorization": "Bearer " + member_token},
    )
    assert joined.status_code == 201, joined.text
    assert joined.json()["status"] == "pending"
    assert joined.json()["role_id"] is None

    members = client.get(
        "/api/teams/" + created.json()["team_id"] + "/members", headers=headers
    )
    assert members.status_code == 200, members.text
    statuses = {m["user_id"]: m["status"] for m in members.json()}
    assert statuses["demo-admin"] == "active"
    assert statuses["demo-member"] == "pending"


def test_invalid_demo_password_is_rejected(tmp_path, monkeypatch):
    monkeypatch.setattr(security.settings, "demo_mode", True)
    client = TestClient(create_app(override_client=DemoStore(tmp_path / "bad.db")))
    response = client.post(
        "/api/auth/login",
        json={"user_id": "admin@questboard.demo", "password": "wrong"},
    )
    assert response.status_code == 401
