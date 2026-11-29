"""Team creation orchestration with per-team Google Drive credentials.

The Drive OAuth client is written to a private per-team file at creation time.
Only non-secret team metadata is persisted in Supabase. This module is the
single implementation used by the HTTP layer; package-level service imports
keep working through the legacy orchestration in ``services/__init__.py``.
"""

from __future__ import annotations

from typing import Any

from ..drive_oauth import set_team_client
from ..schemas import PendingMemberOut, TeamIn, TeamOut
from . import OWNER_POWERS, OWNER_ROLE_NAME
from .categories import seed_categories
from .codes import issue_code

__all__ = ["create_team"]


def _membership_out(client, row: dict) -> PendingMemberOut:
    users = client.table("users").select().eq("id", row.get("user_id")).execute()["data"]
    user = users[0] if users else {}
    return PendingMemberOut(
        user_id=row["user_id"],
        email=user.get("email", ""),
        name=user.get("name"),
        role_id=row.get("role_id"),
        created_at=row.get("created_at", ""),
        status=row.get("status", "pending"),
    )


def create_team(
    client: Any,
    user_id: str,
    payload: TeamIn | dict,
    settings: Any | None = None,
    redirect_uri: str = "",
) -> TeamOut:
    """Create a team with its owner role, categories, code and Drive client."""
    data = TeamIn(**payload) if isinstance(payload, dict) else payload
    team = client.table("teams").insert(
        {
            "name": data.name,
            "preset": data.preset,
            "colour": data.colour,
            "logo_url": data.logo_url,
            "drive_folder_id": None,
            "drive_status": "not_connected",
        }
    ).execute()["data"][0]
    team_id = team["id"]

    # Server-only: the client secret is never part of the Supabase row or of
    # any HTTP response. A failure here must not leave a half-wired team:
    # compensate by removing the row inserted above and re-raise.
    try:
        set_team_client(
            team_id,
            data.drive_client_id,
            data.drive_client_secret,
            redirect_uri,
            settings,
        )
    except Exception:
        client.table("teams").delete().eq("id", team_id).execute()
        raise

    role = client.table("roles").insert(
        {
            "team_id": team_id,
            "name": OWNER_ROLE_NAME,
            "colour": data.colour,
            "icon": "crown",
            "powers": list(OWNER_POWERS),
            "is_owner": True,
        }
    ).execute()["data"][0]

    seed_categories(client, team_id)
    client.table("memberships").insert(
        {
            "team_id": team_id,
            "user_id": user_id,
            "role_id": role["id"],
            "status": "active",
        }
    ).execute()
    code = issue_code(client, team_id)
    return TeamOut(team_id=team_id, name=data.name, code=code, owner_id=user_id)
