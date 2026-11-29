"""Task 2: production auth has no demo login and issues app JWTs for Google users.

All HTTP and tokeninfo calls are stubbed; no network access from pytest.
"""

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

import httpx
import jwt
import pytest
from fastapi.testclient import TestClient

BACKEND = Path(__file__).resolve().parents[1]
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from app import auth_google  # noqa: E402
from app.main import create_app  # noqa: E402
from app.security import verify_bearer  # noqa: E402

pytestmark = pytest.mark.filterwarnings("ignore:The HMAC key is")

CLIENT_ID = "production-client.apps.googleusercontent.com"
SECRET = "production-test-secret-that-is-long-enough-for-hs256"
USER_ID = "google_sub-123"


def _settings() -> SimpleNamespace:
    return SimpleNamespace(
        demo_mode=False,
        jwt_secret=SECRET,
        supabase_url="https://example.supabase.co",
        supabase_service_key="server-side-only-key",
    )


def _claims(**overrides: object) -> dict:
    claims = {
        "aud": CLIENT_ID,
        "iss": "https://accounts.google.com",
        "sub": "sub-123",
        "email": "student@example.com",
        "email_verified": "true",
        "name": "Student",
        "exp": int((datetime.now(timezone.utc) + timedelta(minutes=10)).timestamp()),
    }
    claims.update(overrides)
    return claims


def _stub_tokeninfo(monkeypatch: pytest.MonkeyPatch, claims: dict | None, *, status: int = 200, error: bool = False) -> list[str]:
    """Patch Google tokeninfo; return the list of tokens that were checked."""
    seen: list[str] = []

    def fake_get(url: str, *, params: dict, timeout: float):
        seen.append(params["id_token"])
        if error:
            raise httpx.ConnectError("tokeninfo unavailable")
        return SimpleNamespace(status_code=status, json=lambda: claims or {})

    monkeypatch.setenv("GOOGLE_CLIENT_ID", CLIENT_ID)
    monkeypatch.delenv("QB_GOOGLE_CLIENT_ID", raising=False)
    monkeypatch.setattr(auth_google.httpx, "get", fake_get)
    return seen


def _app(client) -> TestClient:
    return TestClient(create_app(override_settings=_settings(), override_client=client))


def test_demo_login_endpoint_is_absent_in_production(client):
    app = TestClient(create_app(override_settings=_settings(), override_client=client))

    paths = {getattr(route, "path", "") for route in app.app.routes}
    assert "/api/auth/login" not in paths
    response = app.post(
        "/api/auth/login", json={"user_id": "demo-admin", "password": "demo1234"}
    )
    assert response.status_code == 404
    assert response.json()["detail"] == "Not Found"
    assert client.tables.get("demo_tokens", []) == []


@pytest.mark.parametrize(
    "claims,status,error",
    [
        (_claims(aud="wrong-client"), 200, False),
        (_claims(email_verified="false"), 200, False),
        (_claims(iss="https://evil.example.com"), 200, False),
        (_claims(exp=int((datetime.now(timezone.utc) - timedelta(minutes=5)).timestamp())), 200, False),
        (None, 400, False),
        (_claims(), 200, True),
    ],
)
def test_google_exchange_rejects_unverified_tokens(client, monkeypatch, claims, status, error):
    _stub_tokeninfo(monkeypatch, claims, status=status, error=error)

    response = _app(client).post("/api/auth/google", json={"id_token": "bad-token"})
    assert response.status_code == 401
    assert response.json()["detail"] == "invalid google token"
    assert client.tables.get("users", []) == []


def test_google_exchange_creates_supabase_user_and_returns_app_jwt(client, monkeypatch):
    seen = _stub_tokeninfo(monkeypatch, _claims())
    api = _app(client)

    response = api.post("/api/auth/google", json={"id_token": "valid-google-token"})
    assert response.status_code == 200, response.text
    body = response.json()
    assert seen == ["valid-google-token"]
    assert body["user_id"] == USER_ID
    assert body["email"] == "student@example.com"
    assert body["name"] == "Student"
    assert "server-side-only-key" not in response.text

    claims = jwt.decode(body["access_token"], SECRET, algorithms=["HS256"])
    assert claims["sub"] == USER_ID
    assert claims["email"] == "student@example.com"
    assert claims["exp"] > datetime.now(timezone.utc).timestamp()

    rows = client.table("users").select("*").eq("id", USER_ID).execute()["data"]
    assert len(rows) == 1
    assert rows[0]["id"] == rows[0]["user_id"] == USER_ID
    assert rows[0]["email"] == "student@example.com"
    assert rows[0]["status"] == "pending"
    assert "password_hash" not in rows[0]
    assert "salt" not in rows[0]
    assert client.tables.get("demo_tokens", []) == []

    # The app JWT authenticates a fresh user who can go on to create a team.
    user = verify_bearer(body["access_token"], client, SECRET)
    assert user is not None
    assert (user.user_id, user.email, user.team_id, user.status) == (
        USER_ID,
        "student@example.com",
        "",
        "pending",
    )
    assert user.powers == [] and user.category_ids == []


def test_google_exchange_reuses_existing_supabase_user(client, monkeypatch):
    _stub_tokeninfo(monkeypatch, _claims())
    client.table("users").insert(
        {"id": USER_ID, "user_id": USER_ID, "email": "old@example.com"}
    ).execute()
    api = _app(client)

    response = api.post("/api/auth/google", json={"id_token": "valid-google-token"})
    assert response.status_code == 200, response.text
    rows = client.table("users").select("*").eq("id", USER_ID).execute()["data"]
    assert len(rows) == 1
    assert rows[0]["email"] == "student@example.com"


def test_app_jwt_resolves_membership_role_and_category_grants(client, monkeypatch):
    _stub_tokeninfo(monkeypatch, _claims())
    api = _app(client)
    token = api.post("/api/auth/google", json={"id_token": "valid-google-token"}).json()["access_token"]

    client.table("teams").insert({"id": "t1", "name": "Team"}).execute()
    client.table("roles").insert(
        {
            "id": "r1",
            "team_id": "t1",
            "name": "Member",
            "powers": ["post_gig"],
            "is_owner": False,
        }
    ).execute()
    client.table("role_categories").insert(
        {"id": "rc1", "role_id": "r1", "category_id": "tech"}
    ).execute()
    client.table("memberships").insert(
        {"id": "m1", "team_id": "t1", "user_id": USER_ID, "role_id": "r1", "status": "active"}
    ).execute()

    user = verify_bearer(token, client, SECRET)
    assert user is not None
    assert (user.team_id, user.status, user.role_id) == ("t1", "active", "r1")
    assert user.powers == ["post_gig"]
    assert user.category_ids == ["tech"]


def test_demo_tokens_cannot_authenticate_a_production_request(client):
    client.table("users").insert({"id": USER_ID, "user_id": USER_ID, "email": "x@example.com"}).execute()
    client.table("demo_tokens").insert(
        {"token": "legacy-demo-token", "user_id": USER_ID, "expires_at": "2099-01-01T00:00:00Z"}
    ).execute()

    assert verify_bearer("legacy-demo-token", client, SECRET) is None
