"""The caller's effective permissions, resolved from verified server state.

The browser receives only booleans and its own role's power/category ids. No
role table is invented for UI states: volunteer/coordinator are power sets on
the existing role records.
"""

from fastapi import APIRouter, Depends

from ..deps import AuthUser, get_current_user

router = APIRouter(prefix="/api/me", tags=["me"])

REVIEW_POWERS = frozenset({"review_submissions", "review_gigs"})


def _powers(user: AuthUser) -> dict[str, bool]:
    """Derive UI powers from the verified AuthUser; admin bypasses all lists."""
    own = set(user.powers)
    return {
        "can_manage_members": user.is_admin or "manage_members" in own,
        "can_manage_roles": user.is_admin or "manage_roles" in own,
        "can_post_gig": user.is_admin or "post_gig" in own,
        "can_review": user.is_admin or bool(REVIEW_POWERS & own),
    }


@router.get("/permissions")
def permissions(user: AuthUser = Depends(get_current_user)) -> dict:
    """Frozen contract: ten fields, no Drive identifiers or role taxonomy."""
    return {
        "team_id": user.team_id,
        "status": user.status,
        "powers": list(user.powers),
        "category_ids": list(user.category_ids),
        "is_admin": user.is_admin,
        "is_owner": user.is_owner,
        **_powers(user),
    }


__all__ = ["router"]
