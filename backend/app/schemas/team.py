"""Request/response shapes for teams, join codes and membership approval."""

from pydantic import BaseModel, Field


class TeamIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    preset: str = "club"
    colour: str = "#E4572E"
    logo_url: str | None = None
    # A raw folder id or a Drive folder link. Only the extracted id is stored.
    drive_folder_id: str | None = None


class TeamOut(BaseModel):
    team_id: str
    name: str
    code: str
    owner_id: str


class JoinIn(BaseModel):
    code: str = Field(min_length=1)


class PendingMemberOut(BaseModel):
    user_id: str
    email: str = ""
    name: str | None = None
    role_id: str | None = None
    created_at: str = ""
    # Membership state travels with the row so admin queues and join responses
    # can share one shape. The five contracted fields remain unchanged.
    status: str = "pending"

    def __getitem__(self, key: str):
        """Allow row-style field access for consumers of service results."""
        if key not in type(self).model_fields:
            raise KeyError(key)
        return getattr(self, key)
