"""Task 2: gig, group, review, showcase and leaderboard services.

Services are exercised directly with the shared FakeSupabase fixture. The
Review Focus rows from the phase-2 plan each have a dedicated regression test.
"""

import sys
from pathlib import Path

import pytest
from fastapi import HTTPException

BACKEND = Path(__file__).resolve().parents[1]
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from app.deps import AuthUser  # noqa: E402
from app.schemas import TeamIn  # noqa: E402
from app.schemas.gig import GigIn  # noqa: E402
from app.services import create_team  # noqa: E402
from app.services.gigs import (  # noqa: E402
    add_comment,
    add_version,
    approve_group,
    claim_gig,
    create_gig,
    get_gig,
    list_comments,
    list_gigs,
    list_showcase,
    public_leaderboard,
    request_changes,
    submit_group,
)
from app.services.roles import RoleIn, create_role  # noqa: E402
from app.services.scoring import compute_approval_ledger, score_totals  # noqa: E402

DEADLINE = "2027-03-01T17:00:00Z"
ON_TIME = "2027-03-01T16:00:00Z"
OVERDUE = "2027-03-02T09:00:00Z"


def _user(user_id: str, team_id: str, role_id: str, powers=None, categories=None, **kw):
    return AuthUser(
        user_id=user_id,
        email=f"{user_id}@questboard.demo",
        team_id=team_id,
        status=kw.pop("status", "active"),
        role_id=role_id,
        powers=list(powers or []),
        category_ids=list(categories or []),
        is_owner=kw.pop("is_owner", False),
    )


@pytest.fixture
def world(client):
    """One team with an owner, a poster and two members plus real categories."""
    for user_id in ("owner", "poster", "alice", "bob", "reviewer", "techie", "outsider"):
        client.table("users").insert(
            {"id": user_id, "email": f"{user_id}@questboard.demo", "name": user_id.title()}
        ).execute()

    team = create_team(client, "owner", TeamIn(name="Ecolosium", drive_client_id="unit-test-team-client-id", drive_client_secret="unit-test-team-client-secret"))
    team_id = team.team_id
    owner_role = client.table("roles").select().eq("team_id", team_id).eq("is_owner", True).execute()["data"][0]
    categories = {
        row["name"]: row
        for row in client.table("categories").select().eq("team_id", team_id).execute()["data"]
    }

    all_category_ids = [row["id"] for row in categories.values()]
    poster_role = create_role(
        client,
        team_id,
        RoleIn(name="Poster", powers=["post_gig"], category_ids=all_category_ids),
        _user("owner", team_id, owner_role["id"], ["admin", "post_gig", "review_submissions"], is_owner=True),
    )
    tech_role = create_role(
        client,
        team_id,
        RoleIn(
            name="Techie",
            powers=["post_gig"],
            category_ids=[categories["Tech/Coding"]["id"]],
        ),
        _user("owner", team_id, owner_role["id"], ["admin", "post_gig", "review_submissions"], is_owner=True),
    )
    for user_id, role_id in (
        ("poster", poster_role.role_id),
        ("alice", poster_role.role_id),
        ("bob", poster_role.role_id),
        ("reviewer", poster_role.role_id),
        ("techie", tech_role.role_id),
    ):
        client.table("memberships").insert(
            {"team_id": team_id, "user_id": user_id, "role_id": role_id, "status": "active"}
        ).execute()

    owner = _user(
        "owner", team_id, owner_role["id"], ["admin", "post_gig", "review_submissions"], is_owner=True
    )
    return {
        "client": client,
        "team_id": team_id,
        "owner": owner,
        "poster": _user("poster", team_id, poster_role.role_id, ["post_gig"], all_category_ids),
        "alice": _user("alice", team_id, poster_role.role_id, ["post_gig"], all_category_ids),
        "bob": _user("bob", team_id, poster_role.role_id, ["post_gig"], all_category_ids),
        "reviewer": _user(
            "reviewer", team_id, poster_role.role_id, ["post_gig", "review_submissions"], all_category_ids
        ),
        "techie": _user("techie", team_id, tech_role.role_id, ["post_gig"], [categories["Tech/Coding"]["id"]]),
        "tech_id": categories["Tech/Coding"]["id"],
        "art_id": categories["Art & Craft"]["id"],
        "owner_role_id": owner_role["id"],
    }


def _payload(world, **overrides):
    data = {
        "title": "Landing page",
        "brief": "Build a landing page",
        "category_id": world["tech_id"],
        "deadline": "2027-03-01T00:00:00Z",
    }
    data.update(overrides)
    return data


def _rows(client, table, **filters):
    query = client.table(table).select()
    for key, value in filters.items():
        query = query.eq(key, value)
    return query.execute()["data"]


def test_gig_schema_defaults_are_pinned():
    gig = GigIn(title="t", brief="b", category_id="c", deadline="2027-03-01T00:00:00Z")
    assert gig.points == 100 and gig.max_groups == 1 and gig.open_gig is False
    assert gig.note == "" and gig.links == []


def test_happy_path_create_list_claim_version_submit_approve_leaderboard(world):
    client = world["client"]
    gig = create_gig(client, world["poster"], _payload(world))
    assert gig["points"] == 100 and gig["max_groups"] == 1 and gig["open_gig"] is False

    listed = list_gigs(client, world["poster"], world["team_id"])
    assert [row["id"] for row in listed] == [gig["id"]]
    assert get_gig(client, world["poster"], gig["id"])["title"] == "Landing page"

    group = claim_gig(client, world["alice"], gig["id"])
    assert group["status"] in ("claimed", "in_progress")
    assert [m["user_id"] for m in _rows(client, "group_members", group_id=group["id"])] == ["alice"]

    version = add_version(
        client,
        world["alice"],
        gig["id"],
        group["id"],
        {"note": "v1", "body": "Initial build", "links": ["https://example.test/demo"]},
    )
    assert version["version"] == 1 and version["body"] == "Initial build"
    assert submit_group(client, world["alice"], gig["id"], group["id"])["submitted_at"]

    assert list_comments(client, world["alice"], gig["id"], group["id"]) == []
    comment = add_comment(client, world["alice"], gig["id"], group["id"], "Ready for review")
    assert comment["body"] == "Ready for review"
    assert [row["body"] for row in list_comments(client, world["alice"], gig["id"], group["id"])] == [
        "Ready for review"
    ]

    approved = approve_group(client, world["reviewer"], gig["id"], group["id"], "Looks good")
    assert approved["decision"] == "approve"
    ledger = _rows(client, "points_ledger", gig_id=gig["id"])
    # Corrected spec: the 100 base plus the 10 on-time bonus go to the sole member.
    assert ledger and all(row["recipient_id"] == "alice" for row in ledger)
    assert score_totals(ledger) == {"alice": 110}
    assert sum(int(row["amount"]) for row in ledger) == 110
    board = public_leaderboard(client, world["team_id"])
    assert board[0] == {"user_id": "alice", "name": "Alice", "points": 110, "rank": 1}
    assert [row["gig_id"] for row in list_showcase(client, world["poster"], world["team_id"])] == [gig["id"]]


def test_deep_link_to_ungranted_category_is_403_and_list_hides_it(world):
    client = world["client"]
    create_gig(client, world["poster"], _payload(world, category_id=world["art_id"], title="Poster"))
    visible = create_gig(client, world["poster"], _payload(world, title="API"))

    listed = list_gigs(client, world["techie"], world["team_id"])
    assert [row["id"] for row in listed] == [visible["id"]]
    assert get_gig(client, world["techie"], visible["id"])["title"] == "API"
    art = [g for g in _rows(client, "gigs") if g["title"] == "Poster"][0]
    with pytest.raises(HTTPException) as exc:
        get_gig(client, world["techie"], art["id"])
    assert exc.value.status_code == 403


def test_second_claim_loses_with_409(world):
    client = world["client"]
    gig = create_gig(client, world["poster"], _payload(world))
    claim_gig(client, world["alice"], gig["id"])
    with pytest.raises(HTTPException) as exc:
        claim_gig(client, world["bob"], gig["id"])
    assert exc.value.status_code == 409
    assert len(_rows(client, "gig_groups", gig_id=gig["id"])) == 1


def test_open_gig_allows_parallel_groups(world):
    client = world["client"]
    gig = create_gig(client, world["poster"], _payload(world, open_gig=True, max_groups=3))
    assert claim_gig(client, world["alice"], gig["id"])["id"] != claim_gig(
        client, world["bob"], gig["id"]
    )["id"]
    assert len(_rows(client, "gig_groups", gig_id=gig["id"])) == 2


def test_double_approval_is_409_without_duplicate_ledger(world):
    client = world["client"]
    gig = create_gig(client, world["poster"], _payload(world))
    group = claim_gig(client, world["alice"], gig["id"])
    submit_group(client, world["alice"], gig["id"], group["id"])
    approve_group(client, world["reviewer"], gig["id"], group["id"], "ok")
    before = _rows(client, "points_ledger", gig_id=gig["id"])
    with pytest.raises(HTTPException) as exc:
        approve_group(client, world["reviewer"], gig["id"], group["id"], "again")
    assert exc.value.status_code == 409
    assert _rows(client, "points_ledger", gig_id=gig["id"]) == before
    assert len(_rows(client, "reviews", gig_id=gig["id"])) == 1


def test_reviewer_in_claiming_group_cannot_approve(world):
    client = world["client"]
    gig = create_gig(client, world["poster"], _payload(world))
    group = claim_gig(client, world["reviewer"], gig["id"])
    submit_group(client, world["reviewer"], gig["id"], group["id"])
    with pytest.raises(HTTPException) as exc:
        approve_group(client, world["reviewer"], gig["id"], group["id"], "self approve")
    assert exc.value.status_code == 403
    assert _rows(client, "points_ledger", gig_id=gig["id"]) == []


def test_request_changes_increments_revisions_and_penalises_after_first(world):
    client = world["client"]
    gig = create_gig(client, world["poster"], _payload(world))
    group = claim_gig(client, world["alice"], gig["id"])
    # Two members split the 100 base (50/50) and the 10 on-time bonus (5/5).
    client.table("group_members").insert(
        {"group_id": group["id"], "user_id": "bob"}
    ).execute()
    add_version(client, world["alice"], gig["id"], group["id"], {"note": "v1", "body": "draft"})
    submit_group(client, world["alice"], gig["id"], group["id"])
    for _ in range(2):
        request_changes(client, world["reviewer"], gig["id"], group["id"], "more work")
    assert len(_rows(client, "reviews", gig_id=gig["id"], decision="request_changes")) == 2
    submit_group(client, world["alice"], gig["id"], group["id"])
    approve_group(client, world["reviewer"], gig["id"], group["id"], "done")
    totals = score_totals(_rows(client, "points_ledger", gig_id=gig["id"]))
    # Corrected spec: 55 each on time, minus 10 for the second change request.
    assert totals == {"alice": 45, "bob": 45}


def test_overdue_gig_applies_flat_minus_sixty(world):
    client = world["client"]
    gig = create_gig(
        client,
        world["poster"],
        _payload(world, deadline="2026-01-01T00:00:00Z"),
    )
    group = claim_gig(client, world["alice"], gig["id"])
    for user_id in ("bob", "poster", "techie"):
        client.table("group_members").insert(
            {"group_id": group["id"], "user_id": user_id}
        ).execute()
    submit_group(client, world["alice"], gig["id"], group["id"])
    approve_group(client, world["reviewer"], gig["id"], group["id"], "late but accepted")
    # Corrected spec: 25 base each after the split, then a flat -60 per member.
    assert score_totals(_rows(client, "points_ledger", gig_id=gig["id"])) == {
        "alice": -35,
        "bob": -35,
        "poster": -35,
        "techie": -35,
    }


def test_foreign_team_leaderboard_is_public_only(world, client):
    other = create_team(client, "outsider", TeamIn(name="Other Team", drive_client_id="unit-test-team-client-id", drive_client_secret="unit-test-team-client-secret"))
    client.table("users").select().eq("id", "outsider").update({"name": "Outsider"}).execute()
    client.table("points_ledger").insert(
        {
            "team_id": other.team_id,
            "gig_id": "foreign-gig",
            "recipient_id": "outsider",
            "reason": "base",
            "amount": 7,
            "actor_id": "outsider",
            "created_at": "2026-02-01T00:00:00Z",
        }
    ).execute()
    board = public_leaderboard(client, other.team_id)
    assert board == [{"user_id": "outsider", "name": "Outsider", "points": 7, "rank": 1}]
    assert all(set(row) == {"user_id", "name", "points", "rank"} for row in board)


def test_category_filter_and_pending_member_guard(world):
    client = world["client"]
    create_gig(client, world["poster"], _payload(world, title="Tech gig"))
    create_gig(client, world["poster"], _payload(world, category_id=world["art_id"], title="Art gig"))
    assert [g["title"] for g in list_gigs(client, world["owner"], world["team_id"])] == [
        "Tech gig",
        "Art gig",
    ]
    pending = _user("alice", world["team_id"], world["alice"].role_id, ["post_gig"], status="pending")
    with pytest.raises(HTTPException) as exc:
        list_gigs(client, pending, world["team_id"])
    assert exc.value.status_code == 403
    with pytest.raises(HTTPException) as exc:
        list_gigs(client, world["owner"], "another-team")
    assert exc.value.status_code == 403


def test_non_reviewer_cannot_approve_or_request_changes(world):
    client = world["client"]
    gig = create_gig(client, world["poster"], _payload(world))
    group = claim_gig(client, world["alice"], gig["id"])
    submit_group(client, world["alice"], gig["id"], group["id"])
    with pytest.raises(HTTPException) as exc:
        approve_group(client, world["alice"], gig["id"], group["id"], "nope")
    assert exc.value.status_code == 403
    with pytest.raises(HTTPException) as exc:
        request_changes(client, world["alice"], gig["id"], group["id"], "nope")
    assert exc.value.status_code == 403


def test_scoring_helper_signature_is_consumed_verbatim(world):
    rows = compute_approval_ledger(
        gig_id="g",
        group_id="grp",
        team_id=world["team_id"],
        recipients=["a", "b"],
        deadline="2027-03-01T00:00:00Z",
        submitted_at="2027-02-01T00:00:00Z",
        revision_count=0,
        actor_id="reviewer",
    )
    # Two recipients: 50 base + 5 on-time bonus each.
    assert score_totals(rows) == {"a": 55, "b": 55}


@pytest.mark.parametrize(
    "recipients, submitted_at, revision_count, expected",
    [
        (
            ["u5", "u4", "u3", "u2", "u1"],
            ON_TIME,
            0,
            {"u1": 22, "u2": 22, "u3": 22, "u4": 22, "u5": 22},
        ),
        (["c", "a", "b"], ON_TIME, 0, {"a": 38, "b": 36, "c": 36}),
        (
            ["d", "c", "b", "a"],
            OVERDUE,
            0,
            {"a": -35, "b": -35, "c": -35, "d": -35},
        ),
        (["b", "a"], ON_TIME, 2, {"a": 45, "b": 45}),
        (["b", "a"], ON_TIME, 3, {"a": 35, "b": 35}),
    ],
)
def test_controller_ruling_scoring_vectors_are_consumed_verbatim(
    world, recipients, submitted_at, revision_count, expected
):
    rows = compute_approval_ledger(
        gig_id="g",
        group_id="grp",
        team_id=world["team_id"],
        recipients=recipients,
        deadline=DEADLINE,
        submitted_at=submitted_at,
        revision_count=revision_count,
        actor_id="reviewer",
    )
    assert score_totals(rows) == expected
