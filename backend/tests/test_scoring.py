"""Pure scoring math: integer split, bonuses, penalties and idempotent totals.

No network, no Supabase and no Drive are used by these tests.
"""

import re
import sys
from pathlib import Path

# Make the backend package importable when pytest is run from the repo root.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.scoring import compute_approval_ledger, score_totals  # noqa: E402

DEADLINE = "2026-03-01T17:00:00Z"
ON_TIME = "2026-03-01T16:00:00Z"
OVERDUE = "2026-03-02T09:00:00Z"


def _amounts(
    recipients: list[str],
    *,
    deadline: str = DEADLINE,
    submitted_at: str = ON_TIME,
    revision_count: int = 0,
) -> list[int]:
    rows = compute_approval_ledger(
        gig_id="gig-1",
        group_id="group-1",
        team_id="team-1",
        recipients=recipients,
        deadline=deadline,
        submitted_at=submitted_at,
        revision_count=revision_count,
        actor_id="reviewer-1",
    )
    totals = score_totals(rows)
    return [totals[recipient] for recipient in sorted(totals)]


def test_five_recipients_on_time_zero_revisions_split_twenty_each():
    assert _amounts(["u5", "u4", "u3", "u2", "u1"]) == [20, 20, 20, 20, 20]


def test_three_recipients_give_remainder_to_first_sorted_recipient():
    assert _amounts(["c", "a", "b"]) == [34, 33, 33]


def test_single_overdue_recipient_scores_forty():
    assert _amounts(["a"], submitted_at=OVERDUE) == [40]


def test_four_overdue_recipients_lose_sixty_each():
    assert _amounts(["d", "c", "b", "a"], submitted_at=OVERDUE) == [-35, -35, -35, -35]


def test_two_recipients_on_time_with_two_revisions_score_thirty_nine_each():
    assert _amounts(["b", "a"], revision_count=2) == [39, 39]


def test_duplicate_reason_rows_are_ignored_by_score_totals():
    rows = compute_approval_ledger(
        gig_id="gig-1",
        group_id="group-1",
        team_id="team-1",
        recipients=["b", "a"],
        deadline=DEADLINE,
        submitted_at=ON_TIME,
        revision_count=0,
        actor_id="reviewer-1",
    )
    expected = score_totals(rows)
    duplicate = dict(rows[0])
    duplicate["amount"] = 999
    assert score_totals(rows + [duplicate]) == expected


def test_exact_deadline_counts_as_on_time():
    assert _amounts(["b", "a"], submitted_at=DEADLINE) == [50, 50]


def test_mixed_naive_and_aware_timestamps_compare_in_utc():
    # 22:30 UTC is before a naive 23:00 UTC deadline; local wall clock is irrelevant.
    assert _amounts(
        ["b", "a"],
        deadline="2026-03-01T23:00:00",
        submitted_at="2026-03-02T04:00:00+05:30",
    ) == [50, 50]
    # The same instant expressed with Z is still on time.
    assert _amounts(
        ["b", "a"],
        deadline="2026-03-01T23:00:00Z",
        submitted_at="2026-03-01T22:30:00",
    ) == [50, 50]


def test_ledger_rows_are_integer_tenant_scoped_and_actor_attributed():
    rows = compute_approval_ledger(
        gig_id="gig-1",
        group_id="group-1",
        team_id="team-1",
        recipients=["a"],
        deadline=DEADLINE,
        submitted_at=ON_TIME,
        revision_count=0,
        actor_id="reviewer-1",
    )
    assert rows
    for row in rows:
        assert row["gig_id"] == "gig-1"
        assert row["group_id"] == "group-1"
        assert row["team_id"] == "team-1"
        assert row["recipient_id"] == "a"
        assert row["actor_id"] == "reviewer-1"
        assert isinstance(row["amount"], int)
        assert row["created_at"]
        assert isinstance(row["reason"], str) and row["reason"]
    assert len(rows) == 1
    assert rows[0]["amount"] == 100
    assert score_totals(rows) == {"a": 100}


def test_score_totals_handles_duplicate_recipients_once():
    rows = compute_approval_ledger(
        gig_id="gig-1",
        group_id="group-1",
        team_id="team-1",
        recipients=["a", "a"],
        deadline=DEADLINE,
        submitted_at=ON_TIME,
        revision_count=1,
        actor_id="reviewer-1",
    )
    assert score_totals(rows) == {"a": 100}
    assert len({row["recipient_id"] for row in rows}) == 1


PHASE2_TABLES = (
    "gigs",
    "gig_groups",
    "group_members",
    "versions",
    "comments",
    "reviews",
    "points_ledger",
    "certificates",
)


def test_phase2_migration_declares_all_eight_tables_and_ledger_uniqueness():
    sql = open(
        Path(__file__).resolve().parents[1] / "supabase/migrations/0002_phase2.sql"
    ).read().lower()
    for table in PHASE2_TABLES:
        assert re.search(
            rf"create\s+table\s+(?:if\s+not\s+exists\s+)?(?:public\.)?{table}\b", sql
        ), table
        assert f"alter table public.{table} enable row level security" in sql
    assert "unique (gig_id, recipient_id, reason)" in sql
    assert "public.is_active_team_member(team_id)" in sql
    assert "create or replace view public.public_leaderboard" in sql
    assert "create or replace view public.public_certificates" in sql


def test_demo_store_declares_all_phase2_tables():
    from app.demo_store import TABLES

    assert set(PHASE2_TABLES) <= set(TABLES)
