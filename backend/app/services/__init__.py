"""Team services.

Orchestration lives in the package ``__init__`` because Task 3's file ownership
is limited to ``services/__init__.py``, ``codes.py`` and ``categories.py``.
Task 4 adds ``list_categories`` to ``categories.py`` without touching this file.
"""

from fastapi import HTTPException, status

from ..deps import AuthUser, require_power, require_team
from ..drive_oauth import extract_drive_folder_id
from ..schemas import PendingMemberOut, TeamIn, TeamOut
from .categories import seed_categories
from .codes import generate_code, issue_code, lookup_code

OWNER_ROLE_NAME = "Owner"
OWNER_POWERS = (
    "admin",
    "manage_members",
    "manage_roles",
    "post_gig",
    "post_quest",
    "review_submissions",
)

__all__ = [
    "OWNER_POWERS",
    "OWNER_ROLE_NAME",
    "approve_member",
    "create_team",
    "generate_code",
    "join_team",
    "rotate_code",
    "seed_categories",
]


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


def create_team(client, user_id: str, payload: TeamIn | dict) -> TeamOut:
    """Create a team, its single owner role/membership, categories and code."""
    data = TeamIn(**payload) if isinstance(payload, dict) else payload
    try:
        folder_id = extract_drive_folder_id(data.drive_folder_id) if data.drive_folder_id else None
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    team = client.table("teams").insert(
        {
            "name": data.name,
            "preset": data.preset,
            "colour": data.colour,
            "logo_url": data.logo_url,
            "drive_folder_id": folder_id,
            "drive_status": "not_connected",
        }
    ).execute()["data"][0]
    team_id = team["id"]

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


def join_team(client, user_id: str, code: str) -> PendingMemberOut:
    """Redeem an active, unexpired code into a role-less pending membership."""
    row = lookup_code(client, code)
    if row is None:
        raise HTTPException(status_code=404, detail="Join code not found or expired")
    team_id = row["team_id"]

    existing = (
        client.table("memberships")
        .select()
        .eq("team_id", team_id)
        .eq("user_id", user_id)
        .execute()["data"]
    )
    if existing:
        return _membership_out(client, existing[0])

    membership = client.table("memberships").insert(
        {"team_id": team_id, "user_id": user_id, "role_id": None, "status": "pending"}
    ).execute()["data"][0]
    return _membership_out(client, membership)


def approve_member(
    client, team_id: str, user_id: str, role_id: str, actor: AuthUser
) -> PendingMemberOut:
    """Activate ``user_id`` and grant ``role_id``; only members managers may do it."""
    require_team(actor)
    require_power(actor, "manage_members")
    if actor.team_id != team_id:
        raise HTTPException(status_code=403, detail="Cannot manage another team")

    roles = (
        client.table("roles").select().eq("id", role_id).eq("team_id", team_id).execute()["data"]
    )
    if not roles:
        raise HTTPException(status_code=404, detail="Role not found")

    existing = (
        client.table("memberships")
        .select()
        .eq("team_id", team_id)
        .eq("user_id", user_id)
        .execute()["data"]
    )
    if not existing:
        raise HTTPException(status_code=404, detail="Membership not found")
    if existing[0].get("status") != "pending":
        raise HTTPException(status_code=409, detail="Only pending memberships can be approved")
    current_role_id = existing[0].get("role_id")
    if current_role_id:
        current_roles = (
            client.table("roles")
            .select()
            .eq("id", current_role_id)
            .eq("team_id", team_id)
            .execute()["data"]
        )
        if current_roles and current_roles[0].get("is_owner"):
            raise HTTPException(status_code=409, detail="Cannot reassign the team owner")

    rows = (
        client.table("memberships")
        .update({"status": "active", "role_id": role_id, "approved_by": actor.user_id})
        .eq("team_id", team_id)
        .eq("user_id", user_id)
        .execute()["data"]
    )
    if not rows:
        raise HTTPException(status_code=404, detail="Membership not found")
    return _membership_out(client, rows[0])


def rotate_code(client, team_id: str, actor: AuthUser) -> str:
    """Invalidate the current code for ``team_id`` and return a new one."""
    require_team(actor)
    require_power(actor, "manage_members")
    if actor.team_id != team_id:
        raise HTTPException(status_code=403, detail="Cannot manage another team")

    (
        client.table("join_codes")
        .update({"active": False})
        .eq("team_id", team_id)
        .eq("active", True)
        .execute()
    )
    return issue_code(client, team_id)
