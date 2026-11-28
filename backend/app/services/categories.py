"""Built-in category seeding.

Task 4 adds ``list_categories`` here and never modifies ``teams.py``.
"""

from fastapi import HTTPException
from pydantic import BaseModel

from ..deps import AuthUser, require_team, visible_categories

BUILT_IN_CATEGORIES: tuple[str, ...] = (
    "Tech/Coding",
    "Art & Craft",
    "Graphic Design",
    "Photography",
    "Content",
    "Logistics",
    "Sponsors",
    "Documentation",
)


def seed_categories(client, team_id: str) -> None:
    """Insert the eight built-in categories for a newly created team."""
    for name in BUILT_IN_CATEGORIES:
        client.table("categories").insert(
            {"team_id": team_id, "name": name, "built_in": True}
        ).execute()


class CategoryOut(BaseModel):
    """Structured category row; no file ids or external URLs are exposed."""

    id: str
    team_id: str
    name: str
    built_in: bool = False

    def __getitem__(self, key: str):
        if key not in type(self).model_fields:
            raise KeyError(key)
        return getattr(self, key)


def list_categories(client, team_id: str, user: AuthUser) -> list[CategoryOut]:
    """Return only the caller's team categories allowed by their role grants.

    Owner/admin roles see every category in their team; every other role sees
    exactly the ids in ``role_categories``. Pending/removed callers see nothing.
    """
    caller_team = require_team(user)
    if caller_team != team_id:
        raise HTTPException(status_code=403, detail="Cannot read another team")
    rows = client.table("categories").select().eq("team_id", team_id).execute()["data"]
    return [CategoryOut.model_validate(row) for row in visible_categories(user, rows)]


__all__ = ["BUILT_IN_CATEGORIES", "CategoryOut", "list_categories", "seed_categories"]
