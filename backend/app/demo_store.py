"""File-backed SQLite stand-in for the Supabase client (demo mode only).

Offline by design: no HTTP, no cloud, no Drive. Rows are persisted as JSON in a
single SQLite table so the flexible Supabase row shapes (arrays, JSON detail,
etc.) survive a restart. Identical query interface to the test FakeSupabase:

    client.table(name).select(cols).eq(col, value).execute() -> {"data": [...], "error": None}
    client.table(name).insert(row) / .update(patch) / .delete() / .select(...)
"""

import hashlib
import json
import secrets
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

# Logical tables the demo backend supports (plus the token table used by auth_demo).
TABLES = (
    "users",
    "teams",
    "roles",
    "categories",
    "role_categories",
    "memberships",
    "join_codes",
    "activity",
    "demo_tokens",
    "gigs",
    "gig_groups",
    "group_members",
    "versions",
    "comments",
    "reviews",
    "points_ledger",
    "certificates",
)

# Intentionally fake demo password. This is NOT a real credential or secret;
# only its salted sha256 digest is ever stored.
DEMO_PASSWORD = "demo1234"


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def new_salt() -> str:
    return secrets.token_hex(16)


def hash_demo_password(password: str, salt: str) -> str:
    """Salted sha256 of an intentionally fake demo password."""
    return hashlib.sha256((salt + password).encode("utf-8")).hexdigest()


class DemoStore:
    """Thread-safe, persistent, Supabase-shaped client backed by SQLite."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = str(db_path)
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(self.db_path, check_same_thread=False, timeout=30)
        with self._lock:
            self._conn.execute(
                "CREATE TABLE IF NOT EXISTS demo_rows ("
                "table_name TEXT NOT NULL, "
                "id TEXT NOT NULL, "
                "data TEXT NOT NULL, "
                "PRIMARY KEY (table_name, id))"
            )
            self._conn.commit()
            self._seed_users()

    def table(self, name: str) -> "DemoTable":
        return DemoTable(self, name)

    # -- internal storage helpers, all called under self._lock ----------------

    def _all_unlocked(self, name: str) -> list[dict]:
        cursor = self._conn.execute(
            "SELECT data FROM demo_rows WHERE table_name = ?", (name,)
        )
        return [json.loads(row[0]) for row in cursor.fetchall()]

    def _write_all_unlocked(self, name: str, rows: list[dict]) -> None:
        self._conn.execute("DELETE FROM demo_rows WHERE table_name = ?", (name,))
        self._conn.executemany(
            "INSERT INTO demo_rows (table_name, id, data) VALUES (?, ?, ?)",
            [
                (name, str(row.get("id", "")), json.dumps(row))
                for row in rows
            ],
        )
        self._conn.commit()

    def _seed_users(self) -> None:
        """Seed exactly the two fake demo users, once, if they are absent."""
        rows = self._all_unlocked("users")
        for user_id, email, name in (
            ("demo-admin", "admin@questboard.demo", "Demo Admin"),
            ("demo-member", "member@questboard.demo", "Demo Member"),
        ):
            if any(
                row.get("user_id") == user_id or row.get("email") == email
                for row in rows
            ):
                continue
            salt = new_salt()
            rows.append(
                {
                    "id": user_id,
                    "user_id": user_id,
                    "email": email,
                    "name": name,
                    "password_hash": hash_demo_password(DEMO_PASSWORD, salt),
                    "salt": salt,
                    "team_id": "",
                    "status": "pending",
                    "role_id": "",
                    "powers": [],
                    "category_ids": [],
                    "created_at": utc_now(),
                }
            )
        if rows:
            self._write_all_unlocked("users", rows)

    def _execute(
        self,
        name: str,
        op: str,
        *,
        columns: str = "*",
        row: dict | None = None,
        patch: dict | None = None,
        filters: tuple[tuple[str, object], ...] = (),
    ) -> dict:
        with self._lock:
            rows = self._all_unlocked(name)
            matches = [
                existing
                for existing in rows
                if all(existing.get(col) == value for col, value in filters)
            ]

            if op == "insert":
                inserted = dict(row or {})
                inserted.setdefault("id", str(uuid4()))
                inserted.setdefault("created_at", utc_now())
                rows.append(inserted)
                data = [dict(inserted)]
            elif op == "update":
                for existing in matches:
                    existing.update(patch or {})
                    if "updated_at" in existing:
                        existing["updated_at"] = utc_now()
                data = [dict(existing) for existing in matches]
            elif op == "delete":
                ids = {str(existing.get("id", "")) for existing in matches}
                rows[:] = [existing for existing in rows if str(existing.get("id", "")) not in ids]
                data = [dict(existing) for existing in matches]
            else:
                data = [dict(existing) for existing in matches]

            if op in ("insert", "update", "delete"):
                self._write_all_unlocked(name, rows)

            if op == "select" and columns and columns != "*":
                cols = [col.strip() for col in columns.split(",")]
                data = [{col: item.get(col) for col in cols} for item in data]

            return {"data": data, "error": None}


class DemoTable:
    """Fluent query builder; state resets after execute() like PostgREST."""

    def __init__(self, store: DemoStore, name: str) -> None:
        self._store = store
        self._name = name
        self._op = "select"
        self._columns = "*"
        self._row: dict | None = None
        self._patch: dict = {}
        self._filters: list[tuple[str, object]] = []

    def select(self, columns: str = "*") -> "DemoTable":
        self._op = "select"
        self._columns = columns
        return self

    def insert(self, row: dict) -> "DemoTable":
        self._op = "insert"
        self._row = dict(row)
        return self

    def update(self, patch: dict) -> "DemoTable":
        self._op = "update"
        self._patch = dict(patch)
        return self

    def delete(self) -> "DemoTable":
        self._op = "delete"
        return self

    def eq(self, column: str, value: object) -> "DemoTable":
        self._filters.append((column, value))
        return self

    def execute(self) -> dict:
        result = self._store._execute(
            self._name,
            self._op,
            columns=self._columns,
            row=self._row,
            patch=self._patch,
            filters=tuple(self._filters),
        )
        self._op = "select"
        self._columns = "*"
        self._row = None
        self._patch = {}
        self._filters = []
        return result
