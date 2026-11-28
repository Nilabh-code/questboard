"""Task 2: JWT verification and role/category guards.

Fixtures share one FakeSupabase client from conftest; no network access.
"""

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import jwt
import pytest
from fastapi import Depends, FastAPI, HTTPException
from fastapi.testclient import TestClient

BACKEND = Path(__file__).resolve().parents[1]
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from app.config import settings  # noqa: E402
from app.deps import (  # noqa: E402
    AuthUser,
    get_current_user,
    require_category,
    require_power,
    require_team,
    visible_categories,
)
from app.security import verify_bearer  # noqa: E402

# Task 1's fake JWT secret is intentionally short; PyJWT warns on every sign.
pytestmark = pytest.mark.filterwarnings("ignore:The HMAC key is")

USER_ID = "a1"
TEAM_ID = "t"
MEMBER_ROLE_ID = "r-member"
OWNER_ROLE_ID = "r-owner"


def _token(subject: str = USER_ID, secret: str | None = None, **claims) -> str:
    payload = {
        "sub": subject,
        "email": "a@gmail.com",
        "exp": datetime.now(timezone.utc) + timedelta(hours=1),
        **claims,
    }
    return jwt.encode(payload, secret or settings.jwt_secret, algorithm="HS256")


@pytest.fixture
def signed_jwt(client) -> str:
    """A signed token plus its user, active membership and role rows."""
    client.table("users").insert(
        {"id": USER_ID, "email": "a@gmail.com", "name": "A"}
    ).execute()
    client.table("teams").insert({"id": TEAM_ID, "name": "Test Team"}).execute()
    client.table("roles").insert(
        {
            "id": MEMBER_ROLE_ID,
            "team_id": TEAM_ID,
            "name": "Member",
            "colour": "#2A9D8F",
            "icon": "shield",
            "powers": ["post_gig"],
            "is_owner": False,
        }
    ).execute()
    client.table("role_categories").insert(
        {"id": "rc-tech", "role_id": MEMBER_ROLE_ID, "category_id": "tech"}
    ).execute()
    client.table("memberships").insert(
        {
            "id": "m1",
            "team_id": TEAM_ID,
            "user_id": USER_ID,
            "role_id": MEMBER_ROLE_ID,
            "status": "active",
        }
    ).execute()
    return _token()


@pytest.fixture
def member_user() -> AuthUser:
    return AuthUser(
        user_id="u2",
        email="b@gmail.com",
        team_id=TEAM_ID,
        status="active",
        role_id=MEMBER_ROLE_ID,
        powers=[],
        category_ids=[],
    )


@pytest.fixture
def techie_user() -> AuthUser:
    return AuthUser(
        user_id="u3",
        email="c@gmail.com",
        team_id=TEAM_ID,
        status="active",
        role_id="r-techie",
        powers=["post_gig"],
        category_ids=["tech"],
    )


@pytest.fixture
def owner_user() -> AuthUser:
    return AuthUser(
        user_id="u4",
        email="d@gmail.com",
        team_id=TEAM_ID,
        status="active",
        role_id=OWNER_ROLE_ID,
        powers=["admin"],
        category_ids=[],
    )


@pytest.fixture
def pending_user() -> AuthUser:
    return AuthUser(
        user_id="u5",
        email="e@gmail.com",
        team_id=TEAM_ID,
        status="pending",
        role_id="",
        powers=[],
        category_ids=[],
    )


@pytest.fixture
def categories() -> list[dict]:
    return [
        {"id": "tech", "team_id": TEAM_ID, "name": "Tech/Coding"},
        {"id": "art", "team_id": TEAM_ID, "name": "Art & Craft"},
        {"id": "foreign", "team_id": "another-team", "name": "Other team"},
    ]


def _auth_app(client) -> FastAPI:
    app = FastAPI()
    app.state.client = client

    @app.get("/me")
    def me(user: AuthUser = Depends(get_current_user)) -> dict:
        return {"email": user.email}

    return app


def test_verify_bearer_rejects_missing_token(client, signed_jwt):
    assert verify_bearer("", client) is None
    assert verify_bearer("not-a-jwt", client) is None
    assert verify_bearer(_token(secret="rotated-secret"), client) is None
    assert verify_bearer(_token(exp=datetime.now(timezone.utc) - timedelta(minutes=1)), client) is None
    assert verify_bearer(_token(subject="unknown-user"), client) is None
    # The FastAPI dependency maps an invalid token to 401, not a silent pass.
    assert TestClient(_auth_app(client)).get("/me").status_code == 401
    assert (
        TestClient(_auth_app(client)).get(
            "/me", headers={"Authorization": "Bearer tampered"}
        ).status_code
        == 401
    )


def test_verify_bearer_accepts_signed_token(client, signed_jwt):
    user = verify_bearer(signed_jwt, client)
    assert user is not None
    assert user.email == "a@gmail.com"
    assert (user.user_id, user.team_id, user.status, user.role_id) == (
        USER_ID,
        TEAM_ID,
        "active",
        MEMBER_ROLE_ID,
    )
    assert "post_gig" in user.powers
    assert user.category_ids == ["tech"]
    assert (
        TestClient(_auth_app(client)).get(
            "/me", headers={"Authorization": f"Bearer {signed_jwt}"}
        ).json()
        == {"email": "a@gmail.com"}
    )


def test_require_team_rejects_pending_member(pending_user):
    with pytest.raises(HTTPException) as exc:
        require_team(pending_user)
    assert exc.value.status_code == 403

    removed = AuthUser(**{**pending_user.__dict__, "status": "removed"})
    with pytest.raises(HTTPException) as exc:
        require_team(removed)
    assert exc.value.status_code == 403

    # A user with no membership is a conflict, not a permission failure.
    with pytest.raises(HTTPException) as exc:
        require_team(AuthUser(**{**pending_user.__dict__, "team_id": "", "status": ""}))
    assert exc.value.status_code == 409

    assert require_team(techie_user_or_active(pending_user)) == TEAM_ID


def techie_user_or_active(user: AuthUser) -> AuthUser:
    return AuthUser(**{**user.__dict__, "status": "active"})


def test_require_power_rejects_missing_power(member_user, owner_user, categories):
    with pytest.raises(HTTPException) as exc:
        require_power(member_user, "post_gig")
    assert exc.value.status_code == 403

    assert require_power(
        AuthUser(**{**member_user.__dict__, "powers": ["post_gig"]}), "post_gig"
    ).user_id == "u2"
    # Owner/admin bypasses every power, including ones not listed on the role.
    assert require_power(owner_user, "export").user_id == "u4"
    assert "admin" in owner_user.powers
    flagged_owner = AuthUser(**{**owner_user.__dict__, "powers": [], "is_owner": True})
    assert require_power(flagged_owner, "export").user_id == "u4"
    assert [c["id"] for c in visible_categories(flagged_owner, categories)] == [
        "tech",
        "art",
    ]


def test_require_category_filters_visible_categories(
    techie_user, owner_user, categories
):
    assert [c["id"] for c in visible_categories(techie_user, categories)] == ["tech"]
    require_category(techie_user, "tech")
    with pytest.raises(HTTPException) as exc:
        require_category(techie_user, "art")
    assert exc.value.status_code == 403
    with pytest.raises(HTTPException) as exc:
        require_category(techie_user, "foreign")
    assert exc.value.status_code == 403

    # Owner/admin sees all categories in their own team only.
    assert [c["id"] for c in visible_categories(owner_user, categories)] == [
        "tech",
        "art",
    ]
    require_category(owner_user, "art")
