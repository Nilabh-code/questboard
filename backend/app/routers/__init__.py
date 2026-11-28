"""API routers.

``include_routers(app)`` mounts every router owned by phase 1. ``main.py`` is
owned by Task 1, so the assembled app calls this helper rather than Task 3
editing that file.
"""

from .roles import categories_router, router as roles_router
from .teams import router as teams_router

__all__ = ["include_routers", "teams_router", "roles_router", "categories_router"]


def include_routers(app) -> None:
    """Mount the phase-1 team, role and category APIs."""
    app.include_router(teams_router)
    app.include_router(roles_router)
    app.include_router(categories_router)
