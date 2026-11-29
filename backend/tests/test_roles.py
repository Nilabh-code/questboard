"""Task 4: roles, category grants and admin guards.

Services are exercised directly; the two HTTP routers are mounted on a test
app so the guards are also verified through real Bearer-token requests.
"""

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import jwt
import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

BACKEND = Path(__file__).resolve().parents[1]
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from app.config import settings  # noqa: E402
from app.deps import AuthUser  # noqa: E402
from app.routers.roles import categories_router, router  # noqa: E402
from app.schemas import TeamIn  # noqa: E402
from app.services import create_team  # noqa: E402
from app.services.categories import list_categories  # noqa: E402
from app.services.roles import RoleIn, create_role, delete_role, update_role  # noqa: E402

# Task 1's fake JWT secret is intentionally short; PyJWT warns on every sign.
pytestmark = pytest.mark.filterwarnings("ignore:The HMAC key is")


def _token(user_id: str, email: str) -> str:
    return jwt.encode(
        {
            "sub": user_id,
            "email": email,
            "exp": datetime.now(timezone.utc) + timedelta(hours=1),
        },
        settings.jwt_secret,
        algorithm="HS256",
    )


def _app(client) -> TestClient:
    app = FastAPI()
    app.state.client = client
    app.include_router(router)
    app.include_router(categories_router)
    return TestClient(app)


def _auth(user_id: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {_token(user_id, f'u{user_id[-1]}@gmail.com')}"}


@pytest.fixture
def seeded(client):
    for user_id in ("u1", "u2", "u3"):
        client.table("users").insert(
            {"id": user_id, "email": f"u{user_id[-1]}@gmail.com", "name": f"User {user_id}"}
        ).execute()
    result = create_team(
        client, "u1", TeamIn(name="Ecolosium", preset="club", colour="#E4572E", drive_client_id="unit-test-team-client-id", drive_client_secret="unit-test-team-client-secret")
    )
    owner_role = (
        client.table("roles").select().eq("team_id", result.team_id).execute()["data"][0]
    )
    tech = (
        client.table("categories")
        .select()
        .eq("team_id", result.team_id)
        .eq("name", "Tech/Coding")
        .execute()["data"][0]
    )
    return {
        "team_id": result.team_id,
        "owner_role_id": owner_role["id"],
        "tech_category_id": tech["id"],
    }


@pytest.fixture
def owner(seeded):
    return AuthUser(
        user_id="u1",
        email="u1@gmail.com",
        team_id=seeded["team_id"],
        status="active",
        role_id=seeded["owner_role_id"],
        powers=["admin", "manage_members", "manage_roles"],
        category_ids=[],
        is_owner=True,
    )


@pytest.fixture
def member_role(client, seeded, owner):
    role = create_role(
        client,
        seeded["team_id"],
        RoleIn(name="Member", colour="#2A9D8F", icon="users", powers=["post_gig"]),
        owner,
    )
    client.table("memberships").insert(
        {
            "team_id": seeded["team_id"],
            "user_id": "u2",
            "role_id": role.role_id,
            "status": "active",
        }
    ).execute()
    return role


@pytest.fixture
def member_user(seeded, member_role):
    return AuthUser(
        user_id="u2",
        email="u2@gmail.com",
        team_id=seeded["team_id"],
        status="active",
        role_id=member_role.role_id,
        powers=["post_gig"],
        category_ids=[],
    )


def test_builtin_categories_seeded_on_create_team(client, seeded, owner):
    assert len(list_categories(client, seeded["team_id"], owner)) == 8
    r = _app(client).get(
        f"/api/teams/{seeded['team_id']}/categories", headers=_auth("u1")
    )
    assert r.status_code == 200
    assert len(r.json()) == 8


def test_create_role_with_colour_and_powers(client, seeded, owner):
    payload = RoleIn(
        name="Techie",
        colour="#E4572E",
        icon="code",
        powers=["post_gig"],
        category_ids=[],
    )
    assert "is_owner" not in RoleIn.model_fields
    created = create_role(client, seeded["team_id"], payload, owner)
    assert created["colour"] == "#E4572E" and "post_gig" in created["powers"]
    assert created.is_owner is False and created.team_id == seeded["team_id"]

    http_payload = payload.model_copy(update={"name": "Techie HTTP"})
    r = _app(client).post(
        f"/api/teams/{seeded['team_id']}/roles",
        json=http_payload.model_dump(),
        headers=_auth("u1"),
    )
    assert r.status_code == 201
    assert r.json()["name"] == "Techie HTTP"
    assert "post_gig" in r.json()["powers"]


def test_role_category_grants_limit_visibility(client, seeded, owner):
    role = create_role(
        client,
        seeded["team_id"],
        RoleIn(
            name="Techie",
            colour="#2A9D8F",
            icon="code",
            powers=["post_gig"],
            category_ids=[seeded["tech_category_id"]],
        ),
        owner,
    )
    grants = (
        client.table("role_categories")
        .select()
        .eq("role_id", role.role_id)
        .execute()["data"]
    )
    assert [g["category_id"] for g in grants] == [seeded["tech_category_id"]]

    techie = AuthUser(
        user_id="u3",
        email="u3@gmail.com",
        team_id=seeded["team_id"],
        status="active",
        role_id=role.role_id,
        powers=list(role.powers),
        category_ids=list(role.category_ids),
    )
    assert [c["name"] for c in list_categories(client, seeded["team_id"], techie)] == [
        "Tech/Coding"
    ]

    client.table("memberships").insert(
        {
            "team_id": seeded["team_id"],
            "user_id": "u3",
            "role_id": role.role_id,
            "status": "active",
        }
    ).execute()
    r = _app(client).get(
        f"/api/teams/{seeded['team_id']}/categories", headers=_auth("u3")
    )
    assert r.status_code == 200
    assert [c["name"] for c in r.json()] == ["Tech/Coding"]


def test_owner_role_cannot_be_deleted(client, seeded, owner):
    with pytest.raises(HTTPException) as e:
        delete_role(client, seeded["owner_role_id"], owner)
    assert e.value.status_code == 409
    assert len(
        client.table("roles").select().eq("team_id", seeded["team_id"]).execute()["data"]
    ) == 1

    r = _app(client).delete(
        f"/api/teams/{seeded['team_id']}/roles/{seeded['owner_role_id']}",
        headers=_auth("u1"),
    )
    assert r.status_code == 409


def test_owner_role_cannot_be_demoted(client, seeded, owner):
    with pytest.raises(HTTPException) as e:
        update_role(client, seeded["owner_role_id"], {"is_owner": False}, owner)
    assert e.value.status_code == 409
    role = (
        client.table("roles").select().eq("id", seeded["owner_role_id"]).execute()["data"][0]
    )
    assert role["is_owner"] is True

    r = _app(client).patch(
        f"/api/teams/{seeded['team_id']}/roles/{seeded['owner_role_id']}",
        json={"is_owner": False},
        headers=_auth("u1"),
    )
    assert r.status_code == 409


def test_non_admin_cannot_create_role(client, seeded, member_user):
    payload = RoleIn(name="Sneaky", colour="#E4572E", icon="shield", powers=["admin"])
    with pytest.raises(HTTPException) as e:
        create_role(client, seeded["team_id"], payload, member_user)
    assert e.value.status_code == 403
    assert (
        client.table("roles")
        .select()
        .eq("team_id", seeded["team_id"])
        .eq("name", "Sneaky")
        .execute()["data"]
        == []
    )

    r = _app(client).post(
        f"/api/teams/{seeded['team_id']}/roles",
        json=payload.model_dump(),
        headers=_auth("u2"),
    )
    assert r.status_code == 403
