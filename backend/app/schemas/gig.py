"""Structured request/response contracts for gigs, versions and reviews.

All payloads are plain text/link fields: no file ids, external Drive URLs or
client-side permission flags are accepted.
"""

from pydantic import BaseModel, Field


class GigIn(BaseModel):
    """A posted gig. Server-owned fields (team, creator, status) are excluded."""

    title: str = Field(min_length=1, max_length=160)
    brief: str = Field(default="", max_length=20_000)
    category_id: str = Field(min_length=1)
    deadline: str = Field(min_length=1)
    points: int = 100
    max_groups: int = 1
    open_gig: bool = False
    note: str = ""
    links: list[str] = Field(default_factory=list)


class VersionIn(BaseModel):
    """An individual group submission with change note, body and demo links."""

    note: str = ""
    body: str = ""
    links: list[str] = Field(default_factory=list)


class CommentIn(BaseModel):
    """A group-space comment."""

    body: str = Field(min_length=1, max_length=10_000)


class ReviewIn(BaseModel):
    """An approval or change-request decision with a written comment."""

    decision: str = Field(pattern="^(approve|request_changes|reject)$")
    comment: str = ""


class RowModel(BaseModel):
    """Base for service results that are consumed with dict-style indexing."""

    def __getitem__(self, key: str):
        if key not in type(self).model_fields:
            raise KeyError(key)
        return getattr(self, key)


class GigOut(RowModel):
    id: str
    team_id: str
    creator_id: str = ""
    title: str
    brief: str = ""
    category_id: str
    deadline: str
    points: int = 100
    max_groups: int = 1
    open_gig: bool = False
    note: str = ""
    links: list[str] = Field(default_factory=list)
    status: str = "open"
    created_at: str = ""
    updated_at: str = ""


class GroupOut(RowModel):
    id: str
    gig_id: str
    team_id: str = ""
    lead_id: str = ""
    name: str = ""
    status: str = "claimed"
    submitted_at: str | None = None
    approved_at: str | None = None
    created_at: str = ""


class VersionOut(RowModel):
    id: str
    gig_id: str
    group_id: str
    version: int
    note: str = ""
    body: str = ""
    links: list[str] = Field(default_factory=list)
    author_id: str = ""
    created_at: str = ""


class CommentOut(RowModel):
    id: str
    gig_id: str
    group_id: str
    user_id: str
    body: str
    created_at: str = ""


class ReviewOut(RowModel):
    id: str
    gig_id: str
    group_id: str
    team_id: str = ""
    reviewer_id: str = ""
    decision: str
    comment: str = ""
    created_at: str = ""


__all__ = [
    "CommentIn",
    "CommentOut",
    "GigIn",
    "GigOut",
    "GroupOut",
    "ReviewIn",
    "ReviewOut",
    "VersionIn",
    "VersionOut",
]
