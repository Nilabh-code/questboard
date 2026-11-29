"""Public read-only endpoints: leaderboard, showcase and certificates.

These routes take ``team_id`` as a query parameter and never require a Bearer
token. The leaderboard projection is deliberately whitelisted: private gig
detail must never leave the team boundary, so only the four published aggregate
fields can be serialized. Certificates and showcase are derived from already
public aggregate/approved rows.
"""

from typing import Any

from fastapi import APIRouter, Depends

from ..deps import AuthUser, get_db_client
from ..services.gigs import list_showcase, public_leaderboard

leaderboard_router = APIRouter(tags=["leaderboard"])

PUBLIC_FIELDS = ("user_id", "name", "points", "rank")


def _public_viewer(client: Any, team_id: str) -> AuthUser:
    """A tokenless viewer scoped to the requested team.

    The showcase service accepts an ``AuthUser``; an admin-equivalent viewer
    with every category grant in that team keeps the call team-scoped without
    inventing a real member's identity or exposing another team's rows.
    """
    categories = (
        client.table("categories").select("id").eq("team_id", team_id).execute()["data"]
    )
    return AuthUser(
        user_id="public",
        email="",
        team_id=team_id,
        status="active",
        role_id="",
        powers=["admin"],
        category_ids=[row["id"] for row in categories if row.get("id")],
        is_owner=True,
    )


def _totals(ledger: list[dict]) -> dict[str, int]:
    """Sum each recipient's ledger once, ignoring duplicate (gig, reason)."""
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
                row.get("points") or 0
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
    team_id: str, client: Any = Depends(get_db_client)
) -> list[dict]:
    return list_showcase(client, _public_viewer(client, team_id), team_id)


@leaderboard_router.get("/api/certificates")
def certificates_endpoint(
    team_id: str,
    user_id: str,
    client: Any = Depends(get_db_client),
) -> dict:
    issued = client.table("certificates").select("*").eq("team_id", team_id).eq(
        "user_id", user_id
    ).execute()["data"]
    certificate = issued[0] if issued else {}

    ledger = (
        client.table("points_ledger")
        .select("*")
        .eq("team_id", team_id)
        .execute()["data"]
    )
    totals = _totals(ledger)
    ranked = sorted(totals.items(), key=lambda item: (-item[1], item[0]))
    rank = next(
        (index for index, (uid, _) in enumerate(ranked, start=1) if uid == user_id),
        0,
    )
    latest = ""
    for row in ledger:
        stamp = row.get("issued_at") or row.get("created_at") or ""
        if stamp and str(stamp) > latest:
            latest = str(stamp)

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
            or latest
        ),
    }


__all__ = ["leaderboard_router"]
