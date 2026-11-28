"""Role and category HTTP endpoints.

Mounted via the two routers below: ``/api/teams/{team_id}/roles`` and
``/api/teams/{team_id}/categories``. The demo agent's ``main.py`` owns app
assembly; no Drive or Supabase-specific response is produced here.
"""

from fastapi import APIRouter, Depends, Response

from ..deps import AuthUser, get_current_user, get_db_client
from ..services.categories import CategoryOut, list_categories
from ..services.roles import RoleIn, RoleOut, create_role, delete_role, list_roles, update_role

router = APIRouter(prefix="/api/teams/{team_id}/roles", tags=["roles"])
categories_router = APIRouter(prefix="/api/teams/{team_id}/categories", tags=["categories"])


@router.get("", response_model=list[RoleOut])
def list_roles_endpoint(
    team_id: str,
    user: AuthUser = Depends(get_current_user),
    client=Depends(get_db_client),
) -> list[RoleOut]:
    return list_roles(client, team_id, user)


@router.post("", response_model=RoleOut, status_code=201)
def create_role_endpoint(
    team_id: str,
    payload: RoleIn,
    user: AuthUser = Depends(get_current_user),
    client=Depends(get_db_client),
) -> RoleOut:
    return create_role(client, team_id, payload, user)


@router.patch("/{role_id}", response_model=RoleOut)
def update_role_endpoint(
    team_id: str,
    role_id: str,
    payload: dict,
    user: AuthUser = Depends(get_current_user),
    client=Depends(get_db_client),
) -> RoleOut:
    return update_role(client, role_id, payload, user)


@router.delete("/{role_id}", status_code=204)
def delete_role_endpoint(
    team_id: str,
    role_id: str,
    user: AuthUser = Depends(get_current_user),
    client=Depends(get_db_client),
) -> Response:
    delete_role(client, role_id, user)
    return Response(status_code=204)


@categories_router.get("", response_model=list[CategoryOut])
def list_categories_endpoint(
    team_id: str,
    user: AuthUser = Depends(get_current_user),
    client=Depends(get_db_client),
) -> list[CategoryOut]:
    return list_categories(client, team_id, user)


routers = (router, categories_router)

__all__ = ["categories_router", "router", "routers"]
