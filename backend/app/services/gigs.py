"""Gig, group, version, review, showcase and leaderboard services.

All permissions are resolved here from the server-side ``AuthUser``; payloads
never carry role or category decisions. Demo mode uses the injected Supabase-
shaped client only — no network, Drive or file ids are involved.
"""

from datetime import datetime, timezone
from typing import Any

from fastapi import HTTPException, status

from ..deps import (
    AuthUser,
    require_category,
    require_power,
    require_team,
    visible_categories,
)
from ..schemas.gig import CommentIn, GigIn, VersionIn
from .categories import seed_categories
from .scoring import compute_approval_ledger, score_totals

POST_GIG_POWER = "post_gig"
REVIEW_POWER = "review_submissions"

ACTIVE_STATUSES = (
    "claimed",
    "in_progress",
    "submitted",
    "in_review",
    "review",
    "changes_requested",
)
CLOSED_STATUSES = ("approved", "done", "rejected", "cancelled")
PUBLIC_FIELDS = ("user_id", "name", "points", "rank")


def _rows(client: Any, table: str, **filters: Any) -> list[dict]:
    query = client.table(table).select()
    for key, value in filters.items():
        query = query.eq(key, value)
    return [row for row in query.execute().get("data") or [] if isinstance(row, dict)]


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _deny(code: int, detail: str) -> None:
    raise HTTPException(status_code=code, detail=detail)


def _own_team(user: AuthUser, team_id: str) -> str:
    caller_team = require_team(user)
    if team_id and caller_team != team_id:
        _deny(status.HTTP_403_FORBIDDEN, "Cannot read another team")
    return caller_team


def _ensure_categories(client: Any, team_id: str) -> None:
    """Seed the built-in set once for teams created before categories shipped."""
    if not _rows(client, "categories", team_id=team_id):
        seed_categories(client, team_id)


def _allowed_category_ids(client: Any, user: AuthUser, team_id: str) -> set[str]:
    _ensure_categories(client, team_id)
    categories = _rows(client, "categories", team_id=team_id)
    return {
        str(row["id"])
        for row in visible_categories(user, categories)
        if row.get("id")
    }


def _check_category(client: Any, user: AuthUser, category_id: str) -> None:
    """Category grant check on create, detail and every group mutation."""
    require_category(user, category_id)
    rows = _rows(client, "categories", id=category_id)
    if not rows:
        _deny(status.HTTP_404_NOT_FOUND, "Category not found")
    if rows[0].get("team_id") not in (None, user.team_id):
        _deny(status.HTTP_403_FORBIDDEN, "Category is in another team")
    if not user.is_admin and category_id not in _allowed_category_ids(client, user, user.team_id):
        _deny(status.HTTP_403_FORBIDDEN, f"Category not granted: {category_id}")


def _load_gig(client: Any, gig_id: str) -> dict:
    rows = _rows(client, "gigs", id=gig_id)
    if not rows:
        _deny(status.HTTP_404_NOT_FOUND, "Gig not found")
    return rows[0]


def _visible_gig(client: Any, user: AuthUser, gig_id: str) -> dict:
    require_team(user)
    gig = _load_gig(client, gig_id)
    if gig.get("team_id") != user.team_id:
        _deny(status.HTTP_403_FORBIDDEN, "Cannot read another team")
    _check_category(client, user, str(gig.get("category_id") or ""))
    return gig


def _load_group(client: Any, gig_id: str, group_id: str) -> dict:
    rows = _rows(client, "gig_groups", id=group_id)
    if not rows or rows[0].get("gig_id") != gig_id:
        _deny(status.HTTP_404_NOT_FOUND, "Group not found")
    return rows[0]


def _member_ids(client: Any, group_id: str) -> list[str]:
    return sorted(
        str(row["user_id"])
        for row in _rows(client, "group_members", group_id=group_id)
        if row.get("user_id")
    )


def _require_member(client: Any, user: AuthUser, group_id: str) -> None:
    if user.is_admin or user.user_id in _member_ids(client, group_id):
        return
    _deny(status.HTTP_403_FORBIDDEN, "Not a member of this group")


def _record_review(
    client: Any, gig: dict, group: dict, user: AuthUser, decision: str, comment: str
) -> dict:
    return client.table("reviews").insert(
        {
            "gig_id": gig["id"],
            "group_id": group["id"],
            "team_id": gig.get("team_id"),
            "reviewer_id": user.user_id,
            "decision": decision,
            "comment": comment or "",
            "created_at": _utc_now(),
        }
    ).execute()["data"][0]


def _name_for(client: Any, user_id: str) -> str:
    rows = _rows(client, "users", id=user_id)
    if not rows:
        rows = _rows(client, "users", user_id=user_id)
    row = rows[0] if rows else {}
    return str(row.get("name") or row.get("email") or user_id)


def _leaderboard_rows(client: Any, team_id: str, category_id: str | None) -> list[dict]:
    ledger = _rows(client, "points_ledger", team_id=team_id)
    if category_id:
        gig_categories = {
            row["id"]: row.get("category_id") for row in _rows(client, "gigs", team_id=team_id)
        }
        ledger = [
            row
            for row in ledger
            if row.get("category_id") == category_id
            or gig_categories.get(row.get("gig_id")) == category_id
        ]
    return ledger


def _ranked(client: Any, team_id: str, category_id: str | None = None) -> list[dict]:
    """Public aggregate rows with deterministic rank and no private fields."""
    ledger = _leaderboard_rows(client, team_id, category_id)
    totals = score_totals(ledger)
    first_seen: dict[str, str] = {}
    for row in ledger:
        recipient = row.get("recipient_id")
        stamp = str(row.get("created_at") or "")
        if recipient and (recipient not in first_seen or stamp < first_seen[recipient]):
            first_seen[recipient] = stamp
    ordered = sorted(totals, key=lambda uid: (-totals[uid], first_seen.get(uid, ""), uid))
    return [
        {
            "user_id": user_id,
            "name": _name_for(client, user_id),
            "points": int(totals[user_id]),
            "rank": rank,
        }
        for rank, user_id in enumerate(ordered, start=1)
    ]


def _write_certificates(client: Any, gig: dict, recipients: list[str]) -> None:
    """Snapshot the recipient's current total and rank at approval time."""
    ranked = {row["user_id"]: row for row in _ranked(client, gig.get("team_id", ""), None)}
    issued_at = _utc_now()
    for user_id in recipients:
        row = ranked.get(user_id)
        if not row:
            continue
        existing = _rows(
            client,
            "certificates",
            team_id=gig.get("team_id"),
            user_id=user_id,
            gig_id=gig["id"],
        )
        if existing:
            continue
        client.table("certificates").insert(
            {
                "team_id": gig.get("team_id"),
                "user_id": user_id,
                "gig_id": gig["id"],
                "name": row["name"],
                "points": row["points"],
                "rank": row["rank"],
                "issued_at": issued_at,
                "created_at": issued_at,
            }
        ).execute()


# -- gig lifecycle -----------------------------------------------------------


def create_gig(client: Any, user: AuthUser, payload: GigIn | dict) -> dict:
    """Post a gig for the caller's team after a power and category check."""
    require_power(user, POST_GIG_POWER)
    data = GigIn.model_validate(payload)
    _check_category(client, user, data.category_id)
    row = client.table("gigs").insert(
        {
            "team_id": user.team_id,
            "creator_id": user.user_id,
            "title": data.title,
            "brief": data.brief,
            "category_id": data.category_id,
            "deadline": data.deadline,
            "points": data.points,
            "max_groups": data.max_groups,
            "open_gig": data.open_gig,
            "note": data.note,
            "links": list(data.links),
            "status": "open",
            "created_at": _utc_now(),
        }
    ).execute()["data"][0]
    return dict(row)


def list_gigs(client: Any, user: AuthUser, team_id: str) -> list[dict]:
    """List team gigs restricted to the caller's granted categories."""
    _own_team(user, team_id)
    allowed = _allowed_category_ids(client, user, team_id)
    return [
        dict(row)
        for row in _rows(client, "gigs", team_id=team_id)
        if row.get("category_id") in allowed
    ]


def get_gig(client: Any, user: AuthUser, gig_id: str) -> dict:
    """Deep-link detail; an ungranted category is a 403, not a hidden row."""
    return dict(_visible_gig(client, user, gig_id))


def claim_gig(client: Any, user: AuthUser, gig_id: str) -> dict:
    """Claim a gig; only one active group may hold a non-open gig."""
    gig = _visible_gig(client, user, gig_id)
    if gig.get("status") in CLOSED_STATUSES:
        _deny(status.HTTP_409_CONFLICT, "Gig is closed")
    groups = _rows(client, "gig_groups", gig_id=gig_id)
    active = [group for group in groups if group.get("status") in ACTIVE_STATUSES]
    if not gig.get("open_gig") and active:
        _deny(status.HTTP_409_CONFLICT, "Gig already claimed")
    limit = int(gig.get("max_groups") or 1)
    if len(active) >= limit:
        _deny(status.HTTP_409_CONFLICT, "Gig has no free group slots")

    group = client.table("gig_groups").insert(
        {
            "gig_id": gig_id,
            "team_id": gig.get("team_id"),
            "lead_id": user.user_id,
            "name": f"Group {len(groups) + 1}",
            "status": "claimed",
            "created_at": _utc_now(),
        }
    ).execute()["data"][0]
    client.table("group_members").insert(
        {"group_id": group["id"], "user_id": user.user_id, "role": "lead"}
    ).execute()
    if gig.get("status") == "open":
        client.table("gigs").update({"status": "claimed"}).eq("id", gig_id).execute()
    return dict(group)


def add_version(
    client: Any, user: AuthUser, gig_id: str, group_id: str, payload: VersionIn | dict
) -> dict:
    """Append a numbered version by a member of the claiming group."""
    _visible_gig(client, user, gig_id)
    group = _load_group(client, gig_id, group_id)
    _require_member(client, user, group_id)
    data = VersionIn.model_validate(payload)
    previous = _rows(client, "versions", group_id=group_id)
    version = client.table("versions").insert(
        {
            "gig_id": gig_id,
            "group_id": group_id,
            "team_id": group.get("team_id"),
            "version": len(previous) + 1,
            "note": data.note,
            "body": data.body,
            "links": list(data.links),
            "author_id": user.user_id,
            "created_at": _utc_now(),
        }
    ).execute()["data"][0]
    if group.get("status") in ("claimed", "changes_requested"):
        client.table("gig_groups").update({"status": "in_progress"}).eq("id", group_id).execute()
    return dict(version)


def submit_group(client: Any, user: AuthUser, gig_id: str, group_id: str) -> dict:
    """Submit the group's current version for review; no points yet."""
    _visible_gig(client, user, gig_id)
    group = _load_group(client, gig_id, group_id)
    _require_member(client, user, group_id)
    if group.get("status") in ("approved", "done"):
        _deny(status.HTTP_409_CONFLICT, "Group already approved")
    submitted_at = _utc_now()
    updated = client.table("gig_groups").update(
        {"status": "submitted", "submitted_at": submitted_at}
    ).eq("id", group_id).execute()["data"][0]
    client.table("gigs").update({"status": "submitted"}).eq("id", gig_id).execute()
    return dict(updated)


def request_changes(
    client: Any, user: AuthUser, gig_id: str, group_id: str, comment: str
) -> dict:
    """A reviewer sends the submission back; counted as one revision."""
    require_power(user, REVIEW_POWER)
    gig = _visible_gig(client, user, gig_id)
    group = _load_group(client, gig_id, group_id)
    if group.get("status") in ("approved", "done"):
        _deny(status.HTTP_409_CONFLICT, "Group already approved")
    review = _record_review(client, gig, group, user, "request_changes", comment)
    client.table("gig_groups").update({"status": "changes_requested"}).eq("id", group_id).execute()
    client.table("gigs").update({"status": "changes_requested"}).eq("id", gig_id).execute()
    return dict(review)


def approve_group(
    client: Any, user: AuthUser, gig_id: str, group_id: str, comment: str
) -> dict:
    """Approve once, award the ledger, and snapshot certificates."""
    require_power(user, REVIEW_POWER)
    gig = _visible_gig(client, user, gig_id)
    group = _load_group(client, gig_id, group_id)
    recipients = _member_ids(client, group_id)
    if not recipients:
        _deny(status.HTTP_409_CONFLICT, "Group has no members")
    if user.user_id in recipients:
        _deny(status.HTTP_403_FORBIDDEN, "A reviewer cannot approve their own group")
    if group.get("status") in ("approved", "done"):
        _deny(status.HTTP_409_CONFLICT, "Group already approved")

    revisions = len(
        _rows(client, "reviews", gig_id=gig_id, group_id=group_id, decision="request_changes")
    )
    ledger_rows = compute_approval_ledger(
        gig_id=gig_id,
        group_id=group_id,
        team_id=str(gig.get("team_id") or user.team_id),
        recipients=recipients,
        deadline=str(gig.get("deadline") or ""),
        submitted_at=str(group.get("submitted_at") or ""),
        revision_count=revisions,
        actor_id=user.user_id,
    )
    if not ledger_rows:
        _deny(status.HTTP_409_CONFLICT, "Nothing to award")
    expected = {
        (row.get("gig_id"), row.get("recipient_id"), row.get("reason")) for row in ledger_rows
    }
    existing = {
        (row.get("gig_id"), row.get("recipient_id"), row.get("reason"))
        for row in _rows(client, "points_ledger", gig_id=gig_id)
    }
    if expected & existing:
        _deny(status.HTTP_409_CONFLICT, "Gig already approved")

    for row in ledger_rows:
        awarded = dict(row)
        awarded.setdefault("category_id", gig.get("category_id"))
        awarded.setdefault("team_id", gig.get("team_id"))
        client.table("points_ledger").insert(awarded).execute()

    review = _record_review(client, gig, group, user, "approve", comment)
    client.table("gig_groups").update(
        {"status": "approved", "approved_at": _utc_now()}
    ).eq("id", group_id).execute()
    client.table("gigs").update({"status": "done"}).eq("id", gig_id).execute()
    _write_certificates(client, gig, recipients)
    return dict(review)


# -- group space -------------------------------------------------------------


def list_comments(client: Any, user: AuthUser, gig_id: str, group_id: str) -> list[dict]:
    """Read the group's comments; category visibility still applies."""
    _visible_gig(client, user, gig_id)
    _load_group(client, gig_id, group_id)
    return _rows(client, "comments", gig_id=gig_id, group_id=group_id)


def add_comment(
    client: Any, user: AuthUser, gig_id: str, group_id: str, body: str
) -> dict:
    """Write a group comment as a member or a reviewer."""
    gig = _visible_gig(client, user, gig_id)
    group = _load_group(client, gig_id, group_id)
    if not (user.is_admin or REVIEW_POWER in user.powers or user.user_id in _member_ids(client, group_id)):
        _deny(status.HTTP_403_FORBIDDEN, "Cannot comment in this group")
    data = CommentIn.model_validate({"body": body})
    return dict(
        client.table("comments").insert(
            {
                "gig_id": gig_id,
                "group_id": group_id,
                "team_id": gig.get("team_id"),
                "user_id": user.user_id,
                "body": data.body,
                "created_at": _utc_now(),
            }
        ).execute()["data"][0]
    )


# -- showcase and public aggregates ------------------------------------------


def list_showcase(client: Any, user: AuthUser, team_id: str) -> list[dict]:
    """Approved submissions only, filtered by category grants."""
    _own_team(user, team_id)
    allowed = _allowed_category_ids(client, user, team_id)
    gigs = {
        row["id"]: row
        for row in _rows(client, "gigs", team_id=team_id)
        if row.get("category_id") in allowed
    }
    entries: list[dict] = []
    for group in _rows(client, "gig_groups", team_id=team_id):
        if group.get("status") not in ("approved", "done"):
            continue
        gig = gigs.get(group.get("gig_id"))
        if not gig:
            continue
        entries.append(
            {
                "id": gig["id"],
                "gig_id": gig["id"],
                "group_id": group["id"],
                "team_id": team_id,
                "title": gig.get("title", ""),
                "brief": gig.get("brief", ""),
                "category_id": gig.get("category_id"),
                "links": list(gig.get("links") or []),
                "note": gig.get("note", ""),
                "contributors": _member_ids(client, group["id"]),
                "versions": _rows(client, "versions", group_id=group["id"]),
                "submitted_at": group.get("submitted_at"),
                "approved_at": group.get("approved_at"),
            }
        )
    return entries


def public_leaderboard(
    client: Any, team_id: str, category_id: str | None = None
) -> list[dict]:
    """Public aggregate per team; only user_id, name, points and rank escape."""
    return [
        {key: row[key] for key in PUBLIC_FIELDS}
        for row in _ranked(client, team_id, category_id)
    ]


__all__ = [
    "POST_GIG_POWER",
    "REVIEW_POWER",
    "add_comment",
    "add_version",
    "approve_group",
    "claim_gig",
    "create_gig",
    "get_gig",
    "list_comments",
    "list_gigs",
    "list_showcase",
    "public_leaderboard",
    "request_changes",
    "submit_group",
]
