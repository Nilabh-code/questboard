"""API routers.

``include_routers(app)`` mounts every router owned by phase 1. ``main.py`` is
owned by Task 1, so the assembled app calls this helper rather than Task 3
editing that file.
"""

from .teams import router as teams_router

__all__ = ["include_routers", "teams_router"]


def include_routers(app) -> None:
    """Mount the team API on ``app``."""
    app.include_router(teams_router)
