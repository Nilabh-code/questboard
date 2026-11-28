"""Offline demo backend tests: fake login, token verification and SQLite persistence.

No network and no Drive are used anywhere in this module.
"""

import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

# Make the backend package importable when pytest is run from the repo root.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def _settings(db_path):
    """Demo settings object; decoupled from config implementation details."""
    return SimpleNamespace(demo_mode=True, demo_db_path=str(db_path))


def test_login_with_demo_credentials_returns_token(tmp_path):
    from app.auth_demo import login
    from app.demo_store import DemoStore

    store = DemoStore(tmp_path / "login.db")
    result = login(store, "demo-admin", "demo1234")

    assert result is not None
    assert result["user_id"] == "demo-admin"
    assert result["email"] == "admin@questboard.demo"
    assert result["access_token"]


def test_http_login_rejects_invalid_password_with_401(tmp_path):
    from app.demo_store import DemoStore
    from app.main import create_app

    store = DemoStore(tmp_path / "http.db")
    app = create_app(override_settings=_settings(tmp_path / "http.db"), override_client=store)

    with TestClient(app) as client:
        bad = client.post(
            "/api/auth/login", json={"user_id": "demo-admin", "password": "not-the-demo-password"}
        )
        assert bad.status_code == 401

        good = client.post(
            "/api/auth/login", json={"user_id": "demo-admin", "password": "demo1234"}
        )
        assert good.status_code == 200
        assert good.json()["user_id"] == "demo-admin"


def test_verify_demo_token_round_trip(tmp_path):
    from app.auth_demo import login, verify_demo_token
    from app.demo_store import DemoStore

    store = DemoStore(tmp_path / "token.db")
    token = login(store, "member@questboard.demo", "demo1234")["access_token"]
    info = verify_demo_token(token, store)

    assert info["user_id"] == "demo-member"
    assert info["email"] == "member@questboard.demo"
    assert info["team_id"] == ""
    assert info["status"] == "pending"
    assert info["role_id"] == ""
    assert info["powers"] == []
    assert info["category_ids"] == []
    assert verify_demo_token("not-a-real-token", store) is None


def test_get_client_persists_across_two_calls_with_same_db_path(tmp_path, monkeypatch):
    from app import db as db_module

    db_path = tmp_path / "shared.db"
    monkeypatch.setattr(db_module, "settings", _settings(db_path))

    first = db_module.get_client()
    first.table("teams").insert({"name": "Robotics Club"}).execute()

    second = db_module.get_client()
    rows = second.table("teams").select("*").execute()["data"]
    assert any(row["name"] == "Robotics Club" for row in rows)


def test_demo_get_client_never_creates_a_network_client(tmp_path, monkeypatch):
    from app import db as db_module

    monkeypatch.setattr(db_module, "settings", _settings(tmp_path / "offline.db"))

    def explode(*args, **kwargs):
        raise AssertionError("Supabase network client created while demo_mode=True")

    monkeypatch.setattr(db_module, "create_client", explode)
    client = db_module.get_client()
    assert client.__class__.__name__ == "DemoStore"


def test_non_demo_settings_require_supabase_credentials(monkeypatch):
    from app.config import Settings

    for key in ("QB_SUPABASE_URL", "QB_SUPABASE_SERVICE_KEY", "QB_JWT_SECRET"):
        monkeypatch.delenv(key, raising=False)

    with pytest.raises(Exception):
        Settings(demo_mode=False)
