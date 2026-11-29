"""Groups endpoint: additive member_ids projection for the frontend 'My work' view.

Only user ids are projected; the endpoint's other fields and the server-side
get_gig authorization are unchanged.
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

TEAM = "groups-team"
GIG = "groups-gig"
CATEGORY = "groups-category"


@pytest.fixture
def api(client):
    for user_id in ("owner", "lead", "member-a", "member-b", "no-grant"):
        client.table("users").insert(
            {"id": user_id, "email": f"{user_id}@example.com", "name": user_id.title()}
        ).execute()
    client.table("teams").insert({"id": TEAM, "name": "Groups team"}).execute()
    client.table("roles").insert(
        {"id": "owner-role", "team_id": TEAM, "name": "Owner", "powers": ["admin"], "is_owner": True}
    ).execute()
    client.table("roles").insert(
        {"id": "member-role", "team_id": TEAM, "name": "Member", "powers": [], "is_owner": False}
    ).execute()
    client.table("roles").insert(
        {"id": "no-grant-role", "team_id": TEAM, "name": "No grant", "powers": [], "is_owner": False}
    ).execute()
    for user_id, role_id in (
        ("owner", "owner-role"),
        ("lead", "member-role"),
        ("member-a", "member-role"),
        ("member-b", "member-role"),
        ("no-grant", "no-grant-role"),
    ):
        client.table("memberships").insert(
            {"team_id": TEAM, "user_id": user_id, "role_id": role_id, "status": "active"}
        ).execute()

    client.table("categories").insert(
        {"id": CATEGORY, "team_id": TEAM, "name": "Tech/Coding"}
    ).execute()
    client.table("role_categories").insert(
        {"role_id": "member-role", "category_id": CATEGORY}
    ).execute()

    client.table("gigs").insert(
        {"id": GIG, "team_id": TEAM, "category_id": CATEGORY, "title": "Gig", "status": "open"}
    ).execute()
    for group_id, name in (("g1", "Alpha"), ("g2", "Beta")):
        client.table("gig_groups").insert(
            {"id": group_id, "gig_id": GIG, "team_id": TEAM, "name": name, "status": "claimed"}
        ).execute()
    # The lead and a non-lead member share g1; g2 has a different non-lead.
    for member_id, group_id, role in (
        ("lead", "g1", "lead"),
        ("member-a", "g1", "member"),
        ("member-b", "g2", "member"),
    ):
        client.table("group_members").insert(
            {"team_id": TEAM, "group_id": group_id, "user_id": member_id, "role": role}
        ).execute()

    application = FastAPI()
    include_routers(application)
    application.state.client = client
    return TestClient(application)


def _headers(user_id):
    token = jwt.encode({"sub": user_id, "email": f"{user_id}@example.com"}, settings.jwt_secret, algorithm="HS256")
    return {"Authorization": f"Bearer {token}"}


def test_groups_include_member_ids_for_lead_and_non_lead_members(api, client):
    response = api.get(f"/api/gigs/{GIG}/groups", headers=_headers("member-a"))
    assert response.status_code == 200, response.text
    rows = response.json()
    assert len(rows) == 2
    by_id = {row["id"]: row for row in rows}
    assert by_id["g1"]["member_ids"] == ["lead", "member-a"]
    assert by_id["g2"]["member_ids"] == ["member-b"]

    # Additive only: every pre-existing group field is preserved verbatim.
    raw = client.table("gig_groups").select("*").eq("id", "g1").execute()["data"][0]
    assert {key: value for key, value in by_id["g1"].items() if key != "member_ids"} == raw
    # No names, emails or other member attributes leak through the projection.
    assert "@" not in response.text
    assert "Lead" not in response.text
    assert "Member A" not in response.text


def test_groups_still_use_get_gig_authorization(api, client):
    assert api.get(f"/api/gigs/{GIG}/groups", headers=_headers("no-grant")).status_code == 403
    assert api.get("/api/gigs/missing/groups", headers=_headers("owner")).status_code == 404
    assert api.get(f"/api/gigs/{GIG}/groups").status_code == 401

    client.table("teams").insert({"id": "other-team", "name": "Other"}).execute()
    client.table("gigs").insert(
        {"id": "foreign", "team_id": "other-team", "category_id": CATEGORY, "title": "Foreign"}
    ).execute()
    assert api.get("/api/gigs/foreign/groups", headers=_headers("owner")).status_code == 403
