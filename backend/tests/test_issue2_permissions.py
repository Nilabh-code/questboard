"""Frozen /api/me/permissions shape and power derivation (issue #2).

No live Supabase or Google calls: the FastAPI app uses conftest's FakeSupabase.
"""

import sys
from pathlib import Path

import jwt
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

BACKEND = Path(__file__).resolve().parents[1]
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from app.config import settings  # noqa: E402
from app.routers import include_routers  # noqa: E402

TEAM = "team-perms"
FIELDS = {
    "team_id",
    "status",
    "powers",
    "category_ids",
    "is_admin",
    "is_owner",
    "can_manage_members",
    "can_manage_roles",
    "can_post_gig",
    "can_review",
}


def _headers(user_id: str) -> dict[str, str]:
    token = jwt.encode({"sub": user_id, "email": f"{user_id}@example.com"}, settings.jwt_secret, algorithm="HS256")
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def api(client):
    for user_id in ("owner", "manager", "reviewer", "volunteer"):
        client.table("users").insert({"id": user_id, "email": f"{user_id}@example.com"}).execute()
    roles = (
        ("owner-role", ["admin", "manage_content"], True),
        ("manager-role", ["manage_members", "manage_roles", "post_gig", "review_gigs"], False),
        ("reviewer-role", ["review_submissions"], False),
        ("volunteer-role", [], False),
    )
    for role_id, powers, owner in roles:
        client.table("roles").insert(
            {"id": role_id, "team_id": TEAM, "name": role_id, "powers": powers, "is_owner": owner}
        ).execute()
    for index, (user_id, role_id) in enumerate(
        (
            ("owner", "owner-role"),
            ("manager", "manager-role"),
            ("reviewer", "reviewer-role"),
            ("volunteer", "volunteer-role"),
        )
    ):
        client.table("memberships").insert(
            {"id": f"m{index}", "team_id": TEAM, "user_id": user_id, "role_id": role_id, "status": "active"}
        ).execute()
    app = FastAPI()
    include_routers(app)
    app.state.client = client
    return TestClient(app)


def test_permissions_shape_is_exactly_the_frozen_contract(api):
    response = api.get("/api/me/permissions", headers=_headers("volunteer"))
    assert response.status_code == 200
    body = response.json()
    assert set(body) == FIELDS, body
    assert body["team_id"] == TEAM
    assert body["status"] == "active"
    assert body["powers"] == []
    assert body["category_ids"] == []
    assert body["is_admin"] is False
    assert body["is_owner"] is False
    assert all(body[key] is False for key in FIELDS if key.startswith("can_"))


def test_owner_permissions_bypass_every_power(api):
    body = api.get("/api/me/permissions", headers=_headers("owner")).json()
    assert body["is_admin"] is True and body["is_owner"] is True
    assert body["can_manage_members"] is True
    assert body["can_manage_roles"] is True
    assert body["can_post_gig"] is True
    assert body["can_review"] is True


def test_permissions_derive_powers_without_granting_admin(api):
    body = api.get("/api/me/permissions", headers=_headers("manager")).json()
    assert body["is_admin"] is False and body["is_owner"] is False
    assert body["can_manage_members"] is True
    assert body["can_manage_roles"] is True
    assert body["can_post_gig"] is True
    assert body["can_review"] is True  # review_gigs counts as a review power

    reviewer = api.get("/api/me/permissions", headers=_headers("reviewer")).json()
    assert reviewer["can_review"] is True
    assert reviewer["can_manage_roles"] is False
    assert reviewer["can_post_gig"] is False


def test_permissions_require_a_valid_app_jwt(api):
    assert api.get("/api/me/permissions").status_code == 401
    assert api.get("/api/me/permissions", headers={"Authorization": "Bearer tampered"}).status_code == 401
