"""Role definitions, category grants and admin guards.

Every mutation requires the ``manage_roles`` power. The built-in owner role is
immutable with respect to ``is_owner`` and cannot be deleted; no other role may
be promoted, so a team always has exactly one owner.
"""

from fastapi import HTTPException, status
from pydantic import BaseModel, Field

from ..deps import AuthUser, require_power, require_team

MANAGE_ROLES = "manage_roles"
ROLE_FIELDS = ("name", "colour", "icon", "powers", "category_ids")


class RoleIn(BaseModel):
    """Client-supplied role shape; ``is_owner`` is never accepted here."""

    name: str = Field(min_length=1, max_length=80)
    colour: str = "#2A9D8F"
    icon: str = "shield"
    powers: list[str] = Field(default_factory=list)
    category_ids: list[str] = Field(default_factory=list)


class RoleOut(BaseModel):
    """Stored role plus its resolved category grants."""

    role_id: str
    team_id: str
    name: str
    colour: str
    icon: str
    powers: list[str]
    category_ids: list[str]
    is_owner: bool

    def __getitem__(self, key: str):
        if key not in type(self).model_fields:
            raise KeyError(key)
        return getattr(self, key)


def _role_out(client, row: dict) -> RoleOut:
    grants = (
        client.table("role_categories")
        .select("category_id")
        .eq("role_id", row["id"])
        .execute()["data"]
    )
    return RoleOut(
        role_id=row["id"],
        team_id=row["team_id"],
        name=row["name"],
        colour=row.get("colour") or "#2A9D8F",
        icon=row.get("icon") or "shield",
        powers=list(row.get("powers") or []),
        category_ids=[g["category_id"] for g in grants if g.get("category_id")],
        is_owner=bool(row.get("is_owner")),
    )


def _load_role(client, role_id: str, actor: AuthUser) -> dict:
    rows = client.table("roles").select().eq("id", role_id).execute()["data"]
    if not rows:
        raise HTTPException(status_code=404, detail="Role not found")
    row = rows[0]
    if row.get("team_id") != actor.team_id:
        raise HTTPException(status_code=403, detail="Cannot manage another team")
    return row


def _checked_grants(client, team_id: str, category_ids: list[str]) -> list[str]:
    """De-duplicate grants and reject ids outside the caller's team."""
    checked: list[str] = []
    for category_id in dict.fromkeys(category_ids or []):
        rows = (
            client.table("categories")
            .select("id,team_id")
            .eq("id", category_id)
            .execute()["data"]
        )
        if not rows:
            raise HTTPException(status_code=404, detail="Category not found")
        if rows[0].get("team_id") not in (None, team_id):
            raise HTTPException(status_code=403, detail="Category is in another team")
        checked.append(category_id)
    return checked


def _replace_grants(client, role_id: str, category_ids: list[str]) -> None:
    client.table("role_categories").select().eq("role_id", role_id).delete().execute()
    for category_id in category_ids:
        client.table("role_categories").insert(
            {"role_id": role_id, "category_id": category_id}
        ).execute()


def _guard_owner_change(patch: dict) -> None:
    """Reject any attempt to touch ``is_owner``, including demoting the owner.

    The flag is server-owned: even a no-op write on the owner role is refused.
    """
    if "is_owner" in patch:
        raise HTTPException(status_code=409, detail="is_owner is server-controlled")


def list_roles(client, team_id: str, actor: AuthUser) -> list[RoleOut]:
    """List the team's roles for any active member (no power required)."""
    if require_team(actor) != team_id:
        raise HTTPException(status_code=403, detail="Cannot read another team")
    rows = client.table("roles").select().eq("team_id", team_id).execute()["data"]
    return [_role_out(client, row) for row in rows]


def create_role(client, team_id: str, payload: RoleIn | dict, actor: AuthUser) -> RoleOut:
    """Create a non-owner role with colour, powers and category grants."""
    require_power(actor, MANAGE_ROLES)
    if actor.team_id != team_id:
        raise HTTPException(status_code=403, detail="Cannot manage another team")
    data = RoleIn.model_validate(payload) if isinstance(payload, dict) else payload
    if isinstance(payload, dict) and "is_owner" in payload:
        raise HTTPException(status_code=409, detail="is_owner is server-controlled")

    duplicate = (
        client.table("roles")
        .select("id")
        .eq("team_id", team_id)
        .eq("name", data.name)
        .execute()["data"]
    )
    if duplicate:
        raise HTTPException(status_code=409, detail="Role name already exists in team")

    grants = _checked_grants(client, team_id, data.category_ids)
    row = (
        client.table("roles")
        .insert(
            {
                "team_id": team_id,
                "name": data.name,
                "colour": data.colour,
                "icon": data.icon,
                "powers": list(data.powers),
                "is_owner": False,
            }
        )
        .execute()["data"][0]
    )
    _replace_grants(client, row["id"], grants)
    return _role_out(client, row)


def update_role(client, role_id: str, patch: dict, actor: AuthUser) -> RoleOut:
    """Update allowed role fields; category_ids replaces the full grant set."""
    require_power(actor, MANAGE_ROLES)
    row = _load_role(client, role_id, actor)
    _guard_owner_change(patch)

    changes = {key: value for key, value in patch.items() if key in ROLE_FIELDS}
    if not changes:
        return _role_out(client, row)

    merged = RoleIn(
        name=changes["name"] if "name" in changes else str(row.get("name") or ""),
        colour=changes["colour"] if "colour" in changes else str(row.get("colour") or "#2A9D8F"),
        icon=changes["icon"] if "icon" in changes else str(row.get("icon") or "shield"),
        powers=list(changes["powers"]) if "powers" in changes else list(row.get("powers") or []),
        category_ids=list(changes["category_ids"]) if "category_ids" in changes else [],
    )
    update = {key: getattr(merged, key) for key in ROLE_FIELDS if key in changes}
    if "category_ids" in changes:
        update["category_ids"] = _checked_grants(client, row["team_id"], merged.category_ids)
    if "powers" in update:
        update["powers"] = list(update["powers"])

    db_patch = {key: value for key, value in update.items() if key != "category_ids"}
    if db_patch:
        client.table("roles").update(db_patch).eq("id", role_id).execute()
    if "category_ids" in update:
        _replace_grants(client, role_id, update["category_ids"])
    return _role_out(client, client.table("roles").select().eq("id", role_id).execute()["data"][0])


def delete_role(client, role_id: str, actor: AuthUser) -> None:
    """Delete a non-owner role and clear its grants and member assignments."""
    require_power(actor, MANAGE_ROLES)
    row = _load_role(client, role_id, actor)
    if row.get("is_owner"):
        raise HTTPException(status_code=409, detail="Owner role cannot be deleted")

    client.table("role_categories").select().eq("role_id", role_id).delete().execute()
    (
        client.table("memberships")
        .select()
        .eq("role_id", role_id)
        .update({"role_id": None})
        .execute()
    )
    client.table("roles").select().eq("id", role_id).delete().execute()


__all__ = [
    "MANAGE_ROLES",
    "RoleIn",
    "RoleOut",
    "create_role",
    "delete_role",
    "list_roles",
    "update_role",
]
