"""Team creation, join codes, pending approval and category seeding (Task 3).

Task 2 modules (``app.deps`` / ``app.security``) are imported from their frozen
contract; during isolated development a temporary untracked stub supplies them
and is removed before commit. The controller merges branches 1, 2, 3 in order.
"""

import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import jwt
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from fastapi import HTTPException

# Allow ``python -m pytest backend/tests/test_teams.py`` from the repo root.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import settings  # noqa: E402
from app.deps import AuthUser  # noqa: E402
from app.routers.teams import router  # noqa: E402
from app.schemas import TeamIn  # noqa: E402
from app.services import (  # noqa: E402
    approve_member,
    create_team,
    join_team,
    rotate_code,
)

CODE_PATTERN = r"[A-Z]{3}-[A-Z0-9]{4}"


def _make_token(user_id: str, email: str) -> str:
    return jwt.encode(
        {"sub": user_id, "user_id": user_id, "email": email, "role": "authenticated"},
        settings.jwt_secret,
        algorithm="HS256",
    )


@pytest.fixture
def seeded(client):
    """A fresh team with an owner and two known users, built on FakeSupabase."""
    for user_id, email in (
        ("u1", "a@gmail.com"),
        ("u2", "b@gmail.com"),
        ("u3", "c@gmail.com"),
    ):
        client.table("users").insert(
            {"id": user_id, "email": email, "name": f"User {user_id[-1]}"}
        ).execute()

    result = create_team(client, "u1", TeamIn(name="Ecolosium", preset="club", colour="#E4572E", drive_client_id="unit-test-team-client-id", drive_client_secret="unit-test-team-client-secret"))
    owner_role = client.table("roles").select().eq("team_id", result.team_id).execute()["data"][0]
    return {
        "result": result,
        "team_id": result.team_id,
        "role_id": owner_role["id"],
        "code": result.code,
    }


@pytest.fixture
def client_app(client):
    app = FastAPI()
    app.include_router(router)
    app.state.client = client
    return TestClient(app)


@pytest.fixture
def owner(seeded):
    return AuthUser(
        user_id="u1",
        email="a@gmail.com",
        team_id=seeded["team_id"],
        status="active",
        role_id=seeded["role_id"],
        powers=["admin", "manage_members", "manage_roles"],
        category_ids=[],
    )


@pytest.fixture
def pending_headers(client):
    # u2 has been invited into the team but is not approved yet.
    client.table("users").insert(
        {"id": "u2", "email": "b@gmail.com", "name": "User 2"}
    ).execute()
    client.table("memberships").insert(
        {"team_id": "pending-only-team", "user_id": "u2", "status": "pending", "role_id": None}
    ).execute()
    return {"Authorization": f"Bearer {_make_token('u2', 'b@gmail.com')}"}


@pytest.fixture
def expired(client, seeded):
    code = "EXP-0000"
    past = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
    client.table("join_codes").insert(
        {
            "team_id": seeded["team_id"],
            "code": code,
            "active": True,
            "expires_at": past,
        }
    ).execute()
    return code


@pytest.fixture
def pending_member(client, code):
    return join_team(client, "u2", code)


@pytest.fixture
def team_id(seeded):
    return seeded["team_id"]


@pytest.fixture
def role_id(seeded):
    return seeded["role_id"]


@pytest.fixture
def code(seeded):
    return seeded["code"]


@pytest.fixture
def old(seeded):
    return seeded["code"]


@pytest.fixture
def new(client, team_id, owner):
    return rotate_code(client, team_id, owner)


def test_create_team_sets_owner_membership(seeded, client):
    membership = (
        client.table("memberships")
        .select()
        .eq("team_id", seeded["team_id"])
        .eq("user_id", "u1")
        .execute()["data"][0]
    )
    role = client.table("roles").select().eq("id", membership["role_id"]).execute()["data"][0]
    assert membership["status"] == "active" and role["is_owner"] is True
    assert seeded["result"].owner_id == "u1"


def test_create_team_generates_unique_code(code, seeded, client):
    assert re.fullmatch(CODE_PATTERN, code)
    rows = client.table("join_codes").select().eq("code", code).execute()["data"]
    assert len(rows) == 1 and rows[0]["active"] is True
    expires_at = datetime.fromisoformat(rows[0]["expires_at"].replace("Z", "+00:00"))
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    assert timedelta(days=6, hours=23) < expires_at - datetime.now(timezone.utc) <= timedelta(days=7)
    categories = client.table("categories").select().eq("team_id", seeded["team_id"]).execute()["data"]
    assert {c["name"] for c in categories} == {
        "Tech/Coding",
        "Art & Craft",
        "Graphic Design",
        "Photography",
        "Content",
        "Logistics",
        "Sponsors",
        "Documentation",
    }


def test_join_by_valid_code_creates_pending_membership(client, code, team_id):
    assert join_team(client, "u2", code)["status"] == "pending"
    membership = (
        client.table("memberships")
        .select()
        .eq("team_id", team_id)
        .eq("user_id", "u2")
        .execute()["data"][0]
    )
    assert membership["status"] == "pending" and membership["role_id"] is None


def test_join_by_expired_code_is_rejected(client, expired, team_id):
    with pytest.raises(HTTPException) as e:
        join_team(client, "u2", expired)
    assert e.value.status_code == 404
    assert (
        client.table("memberships")
        .select()
        .eq("team_id", team_id)
        .eq("user_id", "u2")
        .execute()["data"]
        == []
    )


def test_pending_member_cannot_list_team_data(client_app, pending_headers):
    r = client_app.get("/api/teams/mine", headers=pending_headers)
    assert r.status_code == 403


def test_approve_member_activates_role(client, team_id, role_id, owner, pending_member):
    result = approve_member(client, team_id, "u2", role_id, owner)
    assert result["status"] == "active" and result["role_id"] == role_id
    membership = (
        client.table("memberships")
        .select()
        .eq("team_id", team_id)
        .eq("user_id", "u2")
        .execute()["data"][0]
    )
    assert membership["approved_by"] == "u1"


def test_rotate_code_invalidates_old_code(client, team_id, owner, old, new):
    assert new != old and re.fullmatch(CODE_PATTERN, new)
    old_rows = client.table("join_codes").select().eq("code", old).execute()["data"]
    assert old_rows[0]["active"] is False
    with pytest.raises(HTTPException) as e:
        join_team(client, "u3", old)
    assert e.value.status_code == 404
