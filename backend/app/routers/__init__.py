"""API routers.

``include_routers(app)`` mounts every router owned by phases 1 and 2. The
assembled ``main.py`` is owned by another task, so it calls this helper rather
than importing individual routers.
"""

from .attachments import attachments_router
from .drive import router as drive_router, teams_drive_router
from .gigs import gigs_router
from .guide import router as guide_router
from .leaderboard import leaderboard_router
from .me import router as me_router
from .roles import categories_router, router as roles_router
from .teams import router as teams_router

__all__ = [
    "include_routers",
    "attachments_router",
    "teams_router",
    "roles_router",
    "categories_router",
    "gigs_router",
    "leaderboard_router",
    "me_router",
    "guide_router",
    "drive_router",
    "teams_drive_router",
]


def include_routers(app) -> None:
    """Mount every production API router, including issue #2's additions."""
    app.include_router(attachments_router)
    app.include_router(teams_router)
    app.include_router(teams_drive_router)
    app.include_router(drive_router)
    app.include_router(guide_router)
    app.include_router(roles_router)
    app.include_router(categories_router)
    app.include_router(gigs_router)
    app.include_router(leaderboard_router)
    app.include_router(me_router)
