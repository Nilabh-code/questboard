"""Read endpoints: leaderboard, showcase and certificates.

The leaderboard is a public aggregate: ``team_id`` selects the team and only
the four whitelisted aggregate fields are serialized. Showcase is a real
projection of approved submissions, so it requires a Bearer token and the
caller's own role/category grants decide what is visible. Certificate
fallbacks are derived from the same team-scoped ledger.
"""

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status

from ..deps import AuthUser, get_current_user, get_db_client, require_team
from ..services.gigs import list_showcase, public_leaderboard

leaderboard_router = APIRouter(tags=["leaderboard"])

PUBLIC_FIELDS = ("user_id", "name", "points", "rank")


def _totals(ledger: list[dict]) -> dict[str, int]:
    """Sum each recipient's ledger ``amount`` once, ignoring duplicate rows."""
    seen: set[tuple[Any, ...]] = set()
    totals: dict[str, int] = {}
    for row in ledger:
        key = (row.get("gig_id"), row.get("recipient_id"), row.get("reason"))
        if key in seen:
            continue
        seen.add(key)
        recipient = row.get("recipient_id") or row.get("user_id")
        if recipient:
            totals[str(recipient)] = totals.get(str(recipient), 0) + int(
                row.get("amount") or 0
            )
    return totals


@leaderboard_router.get("/api/leaderboard")
def leaderboard_endpoint(
    team_id: str,
    category_id: str | None = None,
    client: Any = Depends(get_db_client),
) -> list[dict]:
    rows = public_leaderboard(client, team_id, category_id)
    return [{field: row.get(field) for field in PUBLIC_FIELDS} for row in rows]


@leaderboard_router.get("/api/showcase")
def showcase_endpoint(
    team_id: str,
    user: AuthUser = Depends(get_current_user),
    client: Any = Depends(get_db_client),
) -> list[dict]:
    own_team = require_team(user)
    if team_id != own_team:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Cannot read another team"
        )
    return list_showcase(client, user, user.team_id)


@leaderboard_router.get("/api/certificates")
def certificates_endpoint(
    team_id: str,
    user_id: str,
    client: Any = Depends(get_db_client),
) -> dict:
    memberships = (
        client.table("memberships")
        .select("*")
        .eq("team_id", team_id)
        .eq("user_id", user_id)
        .eq("status", "active")
        .execute()["data"]
    )
    if not memberships:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No active member with that id in this team",
        )

    issued = (
        client.table("certificates")
        .select("*")
        .eq("team_id", team_id)
        .eq("user_id", user_id)
        .execute()["data"]
    )
    certificate = issued[0] if issued else {}

    ledger = (
        client.table("points_ledger")
        .select("*")
        .eq("team_id", team_id)
        .execute()["data"]
    )
    totals = _totals(ledger)

    first_seen: dict[str, str] = {}
    last_seen: dict[str, str] = {}
    for row in ledger:
        recipient = row.get("recipient_id") or row.get("user_id")
        stamp = str(row.get("created_at") or "")
        if not recipient or not stamp:
            continue
        uid = str(recipient)
        if uid not in first_seen or stamp < first_seen[uid]:
            first_seen[uid] = stamp
        if uid not in last_seen or stamp > last_seen[uid]:
            last_seen[uid] = stamp

    ranked = sorted(
        totals,
        key=lambda uid: (-totals[uid], first_seen.get(uid, "9999"), uid),
    )
    rank = next(
        (index for index, uid in enumerate(ranked, start=1) if uid == user_id),
        0,
    )

    users = client.table("users").select("*").eq("id", user_id).execute()["data"]
    if not users:
        users = (
            client.table("users")
            .select("*")
            .eq("user_id", user_id)
            .execute()["data"]
        )
    user = users[0] if users else {}

    return {
        "name": certificate.get("name") or user.get("name") or user.get("email") or user_id,
        "points": (
            int(certificate["points"])
            if certificate.get("points") is not None
            else totals.get(user_id, 0)
        ),
        "rank": (
            int(certificate["rank"])
            if certificate.get("rank") is not None
            else rank
        ),
        "issued_at": (
            certificate.get("issued_at")
            or certificate.get("created_at")
            or last_seen.get(user_id, "")
        ),
    }


__all__ = ["leaderboard_router"]
