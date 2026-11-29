"""Test-only Supabase stand-in. No network access from pytest."""

import os
from uuid import uuid4

import pytest

# Test placeholders only; production Settings has no defaults and must be configured.
os.environ.setdefault("QB_SUPABASE_URL", "http://localhost:54321")
os.environ.setdefault("QB_SUPABASE_SERVICE_KEY", "fake-service-key")
os.environ.setdefault("QB_JWT_SECRET", "fake-jwt-secret-for-tests")

# Placeholder team OAuth values used by unit tests (never real credentials).
TEAM_CLIENT_ID = "unit-test-team-client-id"
TEAM_CLIENT_SECRET = "unit-test-team-client-secret"


@pytest.fixture(autouse=True)
def isolated_drive_token_dir(tmp_path, monkeypatch):
    """Keep every test's per-team credential files out of the repository."""
    monkeypatch.setenv("QB_DRIVE_TOKEN_DIR", str(tmp_path / ".tokens"))


class FakeTable:
    def __init__(self, store: dict[str, list[dict]], name: str) -> None:
        self._store = store
        self._name = name
        self._rows = store.setdefault(name, [])
        self._op = "select"
        self._patch: dict = {}
        self._insert: dict | None = None
        self._filters: list[tuple[str, object]] = []
        self._columns = "*"

    def select(self, columns: str = "*") -> "FakeTable":
        self._op = "select"
        self._columns = columns
        return self

    def insert(self, row: dict) -> "FakeTable":
        self._op = "insert"
        self._insert = dict(row)
        return self

    def update(self, patch: dict) -> "FakeTable":
        self._op = "update"
        self._patch = dict(patch)
        return self

    def delete(self) -> "FakeTable":
        self._op = "delete"
        return self

    def eq(self, column: str, value: object) -> "FakeTable":
        self._filters.append((column, value))
        return self

    def is_(self, column: str, value: object) -> "FakeTable":
        """PostgREST's ``is`` filter (used for NULL checks)."""
        expected = None if value == "null" else value
        self._filters.append((column, expected))
        return self

    def execute(self) -> dict:
        matches = [
            row for row in self._rows
            if all(row.get(column) == value for column, value in self._filters)
        ]

        if self._op == "insert":
            row = dict(self._insert or {})
            row.setdefault("id", str(uuid4()))
            row.setdefault("created_at", "2026-01-01T00:00:00Z")
            self._rows.append(row)
            data = [dict(row)]
        elif self._op == "update":
            for row in matches:
                row.update(self._patch)
            data = [dict(row) for row in matches]
        elif self._op == "delete":
            matching_ids = {id(row) for row in matches}
            self._rows[:] = [row for row in self._rows if id(row) not in matching_ids]
            data = [dict(row) for row in matches]
        else:
            data = [dict(row) for row in matches]

        if self._op == "select" and self._columns != "*":
            columns = [column.strip() for column in self._columns.split(",")]
            data = [{column: row.get(column) for column in columns} for row in data]

        self._op = "select"
        self._patch = {}
        self._insert = None
        self._filters = []
        self._columns = "*"
        return {"data": data, "error": None}


class FakeSupabase:
    def __init__(self) -> None:
        self.tables: dict[str, list[dict]] = {}

    def table(self, name: str) -> FakeTable:
        return FakeTable(self.tables, name)


@pytest.fixture
def client() -> FakeSupabase:
    return FakeSupabase()
