"""Regression tests for real-client result shapes and owner protection."""

import sys
from pathlib import Path

import pytest
from fastapi import HTTPException

BACKEND = Path(__file__).resolve().parents[1]
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from app.db import ClientProxy, ResultProxy  # noqa: E402
from app.deps import AuthUser  # noqa: E402
from app.schemas import TeamIn  # noqa: E402
from app.services import OWNER_POWERS, approve_member, create_team  # noqa: E402


class APIResponseLike:
    """supabase-py 2.x response: attribute access, no mapping interface."""

    def __init__(self, data):
        self.data = data


class RealBuilder:
    def __init__(self, rows):
        self.rows = rows

    def select(self, *args, **kwargs):
        return self

    def update(self, patch):
        self.patch = patch
        return self

    def eq(self, column, value):
        return self

    def execute(self):
        return APIResponseLike(self.rows)


class RealClient:
    def table(self, name):
        return RealBuilder([{"id": "t1", "name": "Test"}])


def test_result_proxy_supports_supabase_api_response():
    result = ResultProxy(APIResponseLike([{"id": "t1"}]))
    assert result["data"] == [{"id": "t1"}]
    assert result.data == [{"id": "t1"}]
    assert ResultProxy({"data": [], "error": None})["data"] == []


def test_client_proxy_normalises_real_response_shape():
    client = ClientProxy(RealClient())
    rows = client.table("teams").select().eq("id", "t1").execute()["data"]
    assert rows == [{"id": "t1", "name": "Test"}]


def test_active_owner_membership_cannot_be_reapproved(client):
    for user_id in ("u1", "u2"):
        client.table("users").insert(
            {"id": user_id, "email": f"{user_id}@example.test", "name": user_id}
        ).execute()
    team = create_team(client, "u1", TeamIn(name="Test team", drive_client_id="unit-test-team-client-id", drive_client_secret="unit-test-team-client-secret"))
    owner_role = client.table("roles").select().eq("team_id", team.team_id).execute()["data"][0]
    actor = AuthUser(
        user_id="u1",
        email="u1@example.test",
        team_id=team.team_id,
        status="active",
        role_id=owner_role["id"],
        powers=list(OWNER_POWERS),
        category_ids=[],
        is_owner=True,
    )
    with pytest.raises(HTTPException) as exc:
        approve_member(client, team.team_id, "u1", owner_role["id"], actor)
    assert exc.value.status_code == 409
    assert "pending" in exc.value.detail
