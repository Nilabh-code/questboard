"""API routers.

``include_routers(app)`` mounts every router owned by phases 1 and 2. The
assembled ``main.py`` is owned by another task, so it calls this helper rather
than importing individual routers.
"""

from .gigs import gigs_router
from .leaderboard import leaderboard_router
from .roles import categories_router, router as roles_router
from .teams import router as teams_router

__all__ = [
    "include_routers",
    "teams_router",
    "roles_router",
    "categories_router",
    "gigs_router",
    "leaderboard_router",
]


def include_routers(app) -> None:
    """Mount the team, role, category, gig and public read APIs."""
    app.include_router(teams_router)
    app.include_router(roles_router)
    app.include_router(categories_router)
    app.include_router(gigs_router)
    app.include_router(leaderboard_router)
