"""Task 3: HTTP contracts for gigs, leaderboard, showcase and certificates.

Every request goes through ``include_routers`` on a fresh app backed by the
shared FakeSupabase fixture, so the mounting and the auth dependency are
exercised as well as the delegated service calls. No network access.
"""

import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import jwt
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

BACKEND = Path(__file__).resolve().parents[1]
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from app.config import settings  # noqa: E402
from app.deps import AuthUser  # noqa: E402
from app.routers import include_routers  # noqa: E402
from app.schemas import TeamIn  # noqa: E402
from app.services import create_team  # noqa: E402
from app.services.roles import RoleIn, create_role  # noqa: E402

# Task 1's fake JWT secret is intentionally short; PyJWT warns on every sign.
pytestmark = pytest.mark.filterwarnings("ignore:The HMAC key is")

DEADLINE = "2027-12-31T23:59:59Z"


def _token(user_id: str) -> str:
    return jwt.encode(
        {
            "sub": user_id,
            "email": f"{user_id}@gmail.com",
            "exp": datetime.now(timezone.utc) + timedelta(hours=1),
        },
        settings.jwt_secret,
        algorithm="HS256",
    )


def _auth(user_id: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {_token(user_id)}"}


def _pk(row: dict, *keys: str):
    """Accept either ``id`` or a domain-specific key from a service row."""
    for key in keys:
        if row.get(key):
            return row[key]
    return None


@pytest.fixture
def api(client) -> TestClient:
    app = FastAPI()
    app.state.client = client
    include_routers(app)
    return TestClient(app)


@pytest.fixture
def seeded(client):
    """Owner, two tech-granted members and one art-granted member."""
    for user_id in ("u1", "u2", "u3", "u4"):
        client.table("users").insert(
            {
                "id": user_id,
                "user_id": user_id,
                "email": f"{user_id}@gmail.com",
                "name": f"User {user_id}",
            }
        ).execute()

    result = create_team(
        client, "u1", TeamIn(name="Ecolosium", preset="club", colour="#E4572E", drive_client_id="unit-test-team-client-id", drive_client_secret="unit-test-team-client-secret")
    )
    team_id = result.team_id
    owner_role = (
        client.table("roles")
        .select()
        .eq("team_id", team_id)
        .eq("is_owner", True)
        .execute()["data"][0]
    )
    tech = (
        client.table("categories")
        .select()
        .eq("team_id", team_id)
        .eq("name", "Tech/Coding")
        .execute()["data"][0]
    )
    art = (
        client.table("categories")
        .select()
        .eq("team_id", team_id)
        .eq("name", "Art & Craft")
        .execute()["data"][0]
    )
    owner = AuthUser(
        user_id="u1",
        email="u1@gmail.com",
        team_id=team_id,
        status="active",
        role_id=owner_role["id"],
        powers=["admin", "manage_members", "manage_roles", "post_gig", "review_submissions"],
        category_ids=[],
        is_owner=True,
    )
    tech_role = create_role(
        client,
        team_id,
        RoleIn(
            name="Techie",
            colour="#2A9D8F",
            icon="code",
            powers=["post_gig", "review_submissions"],
            category_ids=[tech["id"]],
        ),
        owner,
    )
    art_role = create_role(
        client,
        team_id,
        RoleIn(
            name="Artist",
            colour="#E4572E",
            icon="palette",
            powers=["post_gig", "review_submissions"],
            category_ids=[art["id"]],
        ),
        owner,
    )
    for user_id, role_id in (
        ("u2", tech_role.role_id),
        ("u3", tech_role.role_id),
        ("u4", art_role.role_id),
    ):
        client.table("memberships").insert(
            {
                "team_id": team_id,
                "user_id": user_id,
                "role_id": role_id,
                "status": "active",
            }
        ).execute()

    return {
        "team_id": team_id,
        "tech_id": tech["id"],
        "art_id": art["id"],
        "owner_role_id": owner_role["id"],
    }


def _create_gig(api: TestClient, category_id: str, title: str = "Gig") -> str:
    response = api.post(
        "/api/gigs",
        json={
            "title": title,
            "brief": "Build something great",
            "category_id": category_id,
            "deadline": DEADLINE,
        },
        headers=_auth("u1"),
    )
    assert response.status_code == 201, response.text
    return _pk(response.json(), "id", "gig_id")


def _approve_flow(api: TestClient, gig_id: str, claimer: str = "u2") -> str:
    """Claim → version → submit → approve by the (non-member) owner."""
    member = _auth(claimer)
    claim = api.post(f"/api/gigs/{gig_id}/claim", headers=member)
    assert claim.status_code < 300, claim.text
    group_id = _pk(claim.json(), "group_id", "id")
    version = api.post(
        f"/api/gigs/{gig_id}/groups/{group_id}/versions",
        json={"note": "first draft", "links": ["https://example.com/demo"]},
        headers=member,
    )
    assert version.status_code < 300, version.text
    submit = api.post(
        f"/api/gigs/{gig_id}/groups/{group_id}/submit", headers=member
    )
    assert submit.status_code < 300, submit.text
    approve = api.post(
        f"/api/gigs/{gig_id}/groups/{group_id}/approve",
        json={"comment": "looks good"},
        headers=_auth("u1"),
    )
    assert approve.status_code < 300, approve.text
    return group_id


def test_all_contracted_paths_are_mounted(api):
    paths = set(api.app.openapi()["paths"])
    expected = {
        "/api/gigs",
        "/api/gigs/{gig_id}",
        "/api/gigs/{gig_id}/claim",
        "/api/gigs/{gig_id}/groups/{group_id}/versions",
        "/api/gigs/{gig_id}/groups",
        "/api/gigs/{gig_id}/groups/{group_id}/submit",
        "/api/gigs/{gig_id}/groups/{group_id}/request-changes",
        "/api/gigs/{gig_id}/groups/{group_id}/approve",
        "/api/gigs/{gig_id}/groups/{group_id}/comments",
        "/api/leaderboard",
        "/api/showcase",
        "/api/certificates",
    }
    assert expected <= paths


def test_comments_round_trip(api, seeded):
    gig_id = _create_gig(api, seeded["tech_id"], "Commented gig")
    claim = api.post(f"/api/gigs/{gig_id}/claim", headers=_auth("u2"))
    group_id = _pk(claim.json(), "group_id", "id")

    posted = api.post(
        f"/api/gigs/{gig_id}/groups/{group_id}/comments",
        json={"body": "hello from the group"},
        headers=_auth("u2"),
    )
    assert posted.status_code == 201, posted.text
    listed = api.get(
        f"/api/gigs/{gig_id}/groups/{group_id}/comments", headers=_auth("u2")
    )
    assert listed.status_code == 200, listed.text
    assert any(row.get("body") == "hello from the group" for row in listed.json())


def test_create_201_and_list_hides_ungranted_categories(api, seeded, client):
    tech_gig = _create_gig(api, seeded["tech_id"], "Tech gig")
    art_gig = _create_gig(api, seeded["art_id"], "Art gig")

    response = api.get("/api/gigs", headers=_auth("u2"))
    assert response.status_code == 200, response.text
    visible = [_pk(row, "id", "gig_id") for row in response.json()]
    assert tech_gig in visible
    assert art_gig not in visible

    # The art-granted member sees the mirror image.
    response = api.get("/api/gigs", headers=_auth("u4"))
    assert response.status_code == 200, response.text
    visible = [_pk(row, "id", "gig_id") for row in response.json()]
    assert art_gig in visible
    assert tech_gig not in visible


def test_detail_on_ungranted_category_is_403(api, seeded):
    tech_gig = _create_gig(api, seeded["tech_id"], "Tech gig")
    art_gig = _create_gig(api, seeded["art_id"], "Art gig")

    assert api.get(f"/api/gigs/{tech_gig}", headers=_auth("u2")).status_code == 200
    response = api.get(f"/api/gigs/{art_gig}", headers=_auth("u2"))
    assert response.status_code == 403, response.text


def test_claim_race_returns_409_on_second_claim(api, seeded):
    gig_id = _create_gig(api, seeded["tech_id"], "Single-winner gig")
    first = api.post(f"/api/gigs/{gig_id}/claim", headers=_auth("u2"))
    assert first.status_code < 300, first.text
    second = api.post(f"/api/gigs/{gig_id}/claim", headers=_auth("u3"))
    assert second.status_code == 409, second.text


def test_approve_twice_is_409_with_unchanged_ledger(api, seeded, client):
    gig_id = _create_gig(api, seeded["tech_id"], "Scored gig")
    _approve_flow(api, gig_id)

    rows = client.table("points_ledger").select().eq("gig_id", gig_id).execute()["data"]
    assert rows
    before = len(rows)

    group_id = _pk(
        client.table("gig_groups").select().eq("gig_id", gig_id).execute()["data"][0],
        "id",
        "group_id",
    )
    again = api.post(
        f"/api/gigs/{gig_id}/groups/{group_id}/approve",
        json={"comment": "again"},
        headers=_auth("u1"),
    )
    assert again.status_code == 409, again.text
    rows = client.table("points_ledger").select().eq("gig_id", gig_id).execute()["data"]
    assert len(rows) == before


def test_leaderboard_exposes_only_public_fields(api, seeded, client):
    gig_id = _create_gig(api, seeded["tech_id"], "Ranked gig")
    _approve_flow(api, gig_id)

    response = api.get(f"/api/leaderboard?team_id={seeded['team_id']}")
    assert response.status_code == 200, response.text
    assert response.json()
    for row in response.json():
        assert set(row) == {"user_id", "name", "points", "rank"}
        assert isinstance(row["points"], int)
        assert isinstance(row["rank"], int)

    foreign = api.get("/api/leaderboard?team_id=some-other-team")
    assert foreign.status_code == 200, foreign.text
    # No ledger rows exist for that team, so no rows may leak from this one.
    assert foreign.json() == []


def test_showcase_contains_only_approved_entries(api, seeded):
    approved = _create_gig(api, seeded["tech_id"], "Approved gig")
    pending = _create_gig(api, seeded["art_id"], "Pending gig")
    _approve_flow(api, approved)

    response = api.get(
        f"/api/showcase?team_id={seeded['team_id']}", headers=_auth("u1")
    )
    assert response.status_code == 200, response.text
    shown = [_pk(row, "id", "gig_id") for row in response.json()]
    assert approved in shown
    assert pending not in shown


def test_certificates_return_name_points_rank_and_issued_at(api, seeded):
    gig_id = _create_gig(api, seeded["tech_id"], "Certificate gig")
    _approve_flow(api, gig_id)

    response = api.get(
        f"/api/certificates?team_id={seeded['team_id']}&user_id=u2"
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert set(body) == {"name", "points", "rank", "issued_at"}
    assert body["name"]
    assert body["points"] > 0
    assert body["rank"] >= 1
    assert body["issued_at"]


def test_showcase_requires_bearer_token(api, seeded):
    response = api.get(f"/api/showcase?team_id={seeded['team_id']}")
    assert response.status_code == 401, response.text
    assert response.headers.get("WWW-Authenticate") == "Bearer"


def test_showcase_uses_real_category_grants(api, seeded):
    tech = _create_gig(api, seeded["tech_id"], "Granted tech")
    art = _create_gig(api, seeded["art_id"], "Granted art")
    _approve_flow(api, tech)
    _approve_flow(api, art, claimer="u4")

    tech_view = api.get(
        f"/api/showcase?team_id={seeded['team_id']}", headers=_auth("u2")
    )
    assert tech_view.status_code == 200, tech_view.text
    shown = [_pk(row, "id", "gig_id") for row in tech_view.json()]
    assert tech in shown and art not in shown

    art_view = api.get(
        f"/api/showcase?team_id={seeded['team_id']}", headers=_auth("u4")
    )
    assert art_view.status_code == 200, art_view.text
    shown = [_pk(row, "id", "gig_id") for row in art_view.json()]
    assert art in shown and tech not in shown

    foreign = api.get("/api/showcase?team_id=another-team", headers=_auth("u1"))
    assert foreign.status_code == 403, foreign.text


def test_certificate_rejects_user_without_active_team_membership(api, seeded, client):
    team_id = seeded["team_id"]
    client.table("users").insert(
        {
            "id": "outsider",
            "user_id": "outsider",
            "name": "Secret Outsider",
            "email": "outsider@gmail.com",
        }
    ).execute()
    client.table("memberships").insert(
        {"team_id": "other-team", "user_id": "outsider", "status": "active"}
    ).execute()
    client.table("memberships").insert(
        {"team_id": team_id, "user_id": "pending-u", "status": "pending"}
    ).execute()

    for user_id in ("outsider", "pending-u", "unknown-u"):
        response = api.get(
            f"/api/certificates?team_id={team_id}&user_id={user_id}"
        )
        assert response.status_code == 404, response.text
        assert "Secret Outsider" not in response.text


def test_certificate_fallback_sums_amount_and_breaks_ties(api, seeded, client):
    team_id = seeded["team_id"]
    rows = (
        ("u2", "gig_base", 50, "2026-05-01T00:00:00Z", team_id),
        ("u2", "on_time_bonus", 50, "2026-05-04T00:00:00Z", team_id),
        ("u3", "gig_base", 100, "2026-05-02T00:00:00Z", team_id),
        # A foreign-team row for u2 must not affect points, rank or issued_at.
        ("u2", "other_gig", 100000, "2026-06-01T00:00:00Z", "other-team"),
    )
    for user_id, reason, amount, when, row_team in rows:
        client.table("points_ledger").insert(
            {
                "team_id": row_team,
                "gig_id": "tie-gig",
                "recipient_id": user_id,
                "reason": reason,
                "amount": amount,
                "points": 999999,  # stale column; must not be summed
                "created_at": when,
            }
        ).execute()

    u2 = api.get(f"/api/certificates?team_id={team_id}&user_id=u2")
    assert u2.status_code == 200, u2.text
    body = u2.json()
    assert body["points"] == 100
    assert body["rank"] == 1  # equal totals: u2 has the earlier ledger row
    assert body["issued_at"] == "2026-05-04T00:00:00Z"
    assert body["name"] == "User u2"

    u3 = api.get(f"/api/certificates?team_id={team_id}&user_id=u3")
    assert u3.status_code == 200, u3.text
    body = u3.json()
    assert body["points"] == 100
    assert body["rank"] == 2
    assert body["issued_at"] == "2026-05-02T00:00:00Z"


def test_group_and_version_lists_require_auth_and_gig_scope(api, seeded):
    gig_id = _create_gig(api, seeded["tech_id"], "Group list gig")
    claim = api.post(f"/api/gigs/{gig_id}/claim", headers=_auth("u2"))
    assert claim.status_code == 201, claim.text
    group_id = _pk(claim.json(), "group_id", "id")
    version = api.post(
        f"/api/gigs/{gig_id}/groups/{group_id}/versions",
        json={"note": "draft one", "links": []},
        headers=_auth("u2"),
    )
    assert version.status_code == 201, version.text

    other_gig = _create_gig(api, seeded["tech_id"], "Other gig")
    other_claim = api.post(f"/api/gigs/{other_gig}/claim", headers=_auth("u3"))
    other_group = _pk(other_claim.json(), "group_id", "id")

    groups = api.get(f"/api/gigs/{gig_id}/groups", headers=_auth("u1"))
    assert groups.status_code == 200, groups.text
    assert [_pk(row, "id", "group_id") for row in groups.json()] == [group_id]

    versions = api.get(
        f"/api/gigs/{gig_id}/groups/{group_id}/versions", headers=_auth("u1")
    )
    assert versions.status_code == 200, versions.text
    assert [row.get("note") for row in versions.json()] == ["draft one"]

    crossed = api.get(
        f"/api/gigs/{gig_id}/groups/{other_group}/versions", headers=_auth("u1")
    )
    assert crossed.status_code == 200, crossed.text
    assert crossed.json() == []

    assert api.get(f"/api/gigs/{gig_id}/groups").status_code == 401
    assert (
        api.get(f"/api/gigs/{gig_id}/groups/{group_id}/versions").status_code == 401
    )
    assert api.get(f"/api/gigs/{gig_id}/groups", headers=_auth("u4")).status_code == 403
