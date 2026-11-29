"""Pure, offline scoring math for approved gig groups.

All amounts are integers. The 100-point base and the 10-point on-time bonus
are each divided equally among the approved recipients, with the remainder
of each split going to the first recipients in ``user_id`` order. An overdue
submission drops the bonus and applies a flat -60 per member; each change
request after the first costs a further -10 per member. Penalties are emitted
as separate append-only ledger rows, unique per ``(gig_id, recipient_id,
reason)``.

The plan's example vectors were arithmetically inconsistent with the approved
spec. This module implements the corrected spec vectors recorded in the Task 1
report's fix section.
"""

from datetime import datetime, timezone

BASE_POINTS = 100
ON_TIME_BONUS = 10
OVERDUE_PENALTY = 60
REVISION_PENALTY = 10
FREE_CHANGE_REQUESTS = 1

REASON_BASE = "gig_base"
REASON_BONUS = "on_time_bonus"
REASON_OVERDUE = "overdue_penalty"
REASON_REVISION = "revision_penalty"

__all__ = [
    "compute_approval_ledger",
    "score_totals",
    "BASE_POINTS",
    "ON_TIME_BONUS",
    "OVERDUE_PENALTY",
    "REVISION_PENALTY",
    "FREE_CHANGE_REQUESTS",
    "REASON_BASE",
    "REASON_BONUS",
    "REASON_OVERDUE",
    "REASON_REVISION",
]


def _as_utc(value: str) -> datetime:
    """Parse an ISO timestamp and normalise naive/aware values to UTC.

    A naive timestamp is treated as UTC, never as host-local time. Trailing
    ``Z`` is accepted on Python versions that do not parse it directly.
    """
    text = value[:-1] + "+00:00" if value.endswith("Z") else value
    parsed = datetime.fromisoformat(text)
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _split(pot: int, members: list[str]) -> dict[str, int]:
    """Split an integer pot equally; leftover points go to the first user_ids."""
    each, remainder = divmod(pot, len(members))
    return {
        member: each + (1 if index < remainder else 0)
        for index, member in enumerate(members)
    }


def compute_approval_ledger(
    *,
    gig_id: str,
    group_id: str,
    team_id: str,
    recipients: list[str],
    deadline: str,
    submitted_at: str,
    revision_count: int,
    actor_id: str,
) -> list[dict]:
    """Build the append-only ledger rows for one approval, once.

    The caller is responsible for awarding only once; this function is pure
    and performs no I/O. Duplicate recipients collapse to one member.
    """
    members = sorted(set(recipients))
    if not members:
        return []

    on_time = _as_utc(submitted_at) <= _as_utc(deadline)
    revisions = max(0, int(revision_count))
    penalised_requests = max(0, revisions - FREE_CHANGE_REQUESTS)
    base_shares = _split(BASE_POINTS, members)
    bonus_shares = _split(ON_TIME_BONUS, members) if on_time else {}
    created_at = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")

    rows: list[dict] = []

    def add(recipient: str, reason: str, amount: int) -> None:
        rows.append(
            {
                "gig_id": gig_id,
                "group_id": group_id,
                "team_id": team_id,
                "recipient_id": recipient,
                "reason": reason,
                "amount": int(amount),
                "actor_id": actor_id,
                "created_at": created_at,
            }
        )

    for recipient in members:
        add(recipient, REASON_BASE, base_shares[recipient])
        if on_time:
            add(recipient, REASON_BONUS, bonus_shares[recipient])
        else:
            # Overdue is a flat penalty per member; no bonus is earned.
            add(recipient, REASON_OVERDUE, -OVERDUE_PENALTY)
        if penalised_requests:
            # Every change request after the first costs 10 per member,
            # whether the submission was on time or overdue.
            add(
                recipient,
                REASON_REVISION,
                -REVISION_PENALTY * penalised_requests,
            )

    return rows


def score_totals(rows: list[dict]) -> dict[str, int]:
    """Sum ledger rows by recipient, ignoring repeated ledger identities.

    ``(gig_id, recipient_id, reason)`` is the ledger's uniqueness key, so a
    duplicated source row cannot award points twice.
    """
    seen: set[tuple[object, object, object]] = set()
    totals: dict[str, int] = {}
    for row in rows:
        recipient = row.get("recipient_id")
        if not isinstance(recipient, str) or not recipient:
            continue
        identity = (row.get("gig_id"), recipient, row.get("reason"))
        if identity in seen:
            continue
        seen.add(identity)
        amount = row.get("amount", row.get("points", 0))
        totals[recipient] = totals.get(recipient, 0) + int(amount or 0)
    return totals
