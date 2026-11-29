"""Request/response shapes for teams, join codes and membership approval."""

from pydantic import BaseModel, Field, field_validator


class TeamIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    preset: str = "club"
    colour: str = "#E4572E"
    logo_url: str | None = None
    # Each team brings its own Google OAuth client. These are server-only:
    # the secret is written to a private file, never returned or stored in DB.
    drive_client_id: str = Field(min_length=1, max_length=500)
    drive_client_secret: str = Field(min_length=1, max_length=500)

    @field_validator("drive_client_id", "drive_client_secret")
    @classmethod
    def _non_blank_drive_credential(cls, value: str) -> str:
        """Reject whitespace-only credentials before any team row is inserted."""
        stripped = value.strip()
        if not stripped:
            raise ValueError("must contain a non-whitespace value")
        return stripped

    @property
    def drive_folder_id(self) -> None:
        """Legacy compatibility only: creation never accepts a folder id.

        The folder is chosen after consent through
        ``POST /api/teams/{team_id}/drive/folder``. This property is not a
        pydantic field, so it cannot be supplied in the create payload.
        """
        return None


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
