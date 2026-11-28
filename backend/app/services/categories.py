"""Built-in category seeding.

Task 4 adds ``list_categories`` here and never modifies ``teams.py``.
"""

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
