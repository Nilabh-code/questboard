"""Production Supabase config/client and final-schema contract tests.

Everything here is offline: credentials are dummy *test* values and
``create_client`` is patched, so no network call or real secret is involved.
"""

import re
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

BACKEND = Path(__file__).resolve().parents[1]
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from app.config import Settings  # noqa: E402

MIGRATIONS = BACKEND / "supabase" / "migrations"
CREDENTIAL_ENV = (
    "QB_SUPABASE_URL",
    "SUPABASE_URL",
    "QB_SUPABASE_SERVICE_KEY",
    "SUPABASE_SERVICE_ROLE_KEY",
    "SUPABASE_SERVICE_KEY",
    "QB_JWT_SECRET",
    "JWT_SECRET",
)


@pytest.fixture
def clean_env(monkeypatch):
    for name in CREDENTIAL_ENV:
        monkeypatch.delenv(name, raising=False)
    return monkeypatch


def test_settings_fail_without_supabase_url_and_service_role_key(clean_env):
    with pytest.raises(ValidationError) as exc:
        Settings()
    message = str(exc.value)
    assert "SUPABASE_URL" in message
    assert "SUPABASE_SERVICE_ROLE_KEY" in message


def test_settings_accept_bare_production_env_names(clean_env):
    clean_env.setenv("SUPABASE_URL", "https://example.supabase.co")
    clean_env.setenv("SUPABASE_SERVICE_ROLE_KEY", "test-service-role-key")
    clean_env.setenv("JWT_SECRET", "test-jwt-secret")
    clean_env.setenv("GOOGLE_CLIENT_ID", "unit-test-sign-in-client-id")
    # Legacy host-wide Drive settings must not become global configuration.
    clean_env.setenv("GOOGLE_CLIENT_SECRET", "unit-test-sign-in-client-secret")
    clean_env.setenv("GOOGLE_DRIVE_SERVICE_ACCOUNT_JSON", "/srv/secrets/drive.json")
    clean_env.setenv("GOOGLE_DRIVE_FOLDER_ID", "test-folder-id")

    config = Settings()
    assert config.supabase_url == "https://example.supabase.co"
    assert config.supabase_service_key == "test-service-role-key"
    assert config.supabase_service_role_key == "test-service-role-key"
    assert config.jwt_secret == "test-jwt-secret"
    assert config.google_client_id == "unit-test-sign-in-client-id"
    assert not hasattr(config, "google_client_secret")
    assert not hasattr(config, "google_drive_service_account_json")
    assert not hasattr(config, "google_drive_folder_id")


def test_settings_keep_qb_prefixed_env_names(clean_env):
    clean_env.setenv("QB_SUPABASE_URL", "https://legacy.supabase.co")
    clean_env.setenv("QB_SUPABASE_SERVICE_KEY", "legacy-key")
    clean_env.setenv("QB_JWT_SECRET", "legacy-secret")

    config = Settings()
    assert config.supabase_url == "https://legacy.supabase.co"
    assert config.supabase_service_key == "legacy-key"
    assert config.jwt_secret == "legacy-secret"


def test_drive_redirect_has_no_host_default_and_env_override_wins(clean_env):
    for name in ("DRIVE_OAUTH_REDIRECT_URI", "QB_DRIVE_OAUTH_REDIRECT_URI"):
        clean_env.delenv(name, raising=False)
    clean_env.setenv("SUPABASE_URL", "https://example.supabase.co")
    clean_env.setenv("SUPABASE_SERVICE_ROLE_KEY", "test-service-role-key")
    clean_env.setenv("JWT_SECRET", "test-jwt-secret")

    assert Settings().drive_oauth_redirect_uri is None

    clean_env.setenv("DRIVE_OAUTH_REDIRECT_URI", "https://app.example/api/drive/callback")
    assert Settings().drive_oauth_redirect_uri == "https://app.example/api/drive/callback"


def test_production_client_factory_rejects_missing_credentials(clean_env):
    from app.supabase_client import get_production_client

    # A plain namespace exercises the factory guard with an empty configuration.
    config = SimpleNamespace()
    with pytest.raises(RuntimeError) as exc:
        get_production_client(config)
    assert "SUPABASE_URL" in str(exc.value)
    assert "SUPABASE_SERVICE_ROLE_KEY" in str(exc.value)


def test_production_client_factory_uses_url_and_service_role_key(clean_env):
    from app import supabase_client

    config = SimpleNamespace(
        supabase_url="https://example.supabase.co",
        supabase_service_key="test-service-role-key",
    )
    sentinel = object()
    calls = []

    def fake_create_client(url, key):
        calls.append((url, key))
        return sentinel

    clean_env.setattr(supabase_client, "create_client", fake_create_client)
    assert supabase_client.get_production_client(config) is sentinel
    assert calls == [("https://example.supabase.co", "test-service-role-key")]


def test_get_client_keeps_name_and_uses_production_factory(clean_env):
    from app import db

    calls = []

    def fake_table(name):
        calls.append(name)
        return object()

    sentinel = SimpleNamespace(table=fake_table)
    clean_env.setattr(db, "get_production_client", lambda: sentinel)

    client = db.get_client()
    assert client.__class__.__name__ == "ClientProxy"
    assert getattr(client, "_client") is sentinel
    assert client.table("teams") is not None
    assert calls == ["teams"]


def test_final_migration_declares_every_app_table_and_attachments_columns():
    sql = (MIGRATIONS / "0003_production.sql").read_text(encoding="utf-8").lower()
    required = {
        "users",
        "teams",
        "memberships",
        "categories",
        "gigs",
        "gig_groups",
        "group_members",
        "versions",
        "comments",
        "reviews",
        "points_ledger",
        "attachments",
    }
    declared = set(re.findall(r"create\s+table\s+if\s+not\s+exists\s+public\.(\w+)", sql))
    assert required <= declared, required - declared

    block = re.search(
        r"create\s+table\s+if\s+not\s+exists\s+public\.attachments\s*\((.*?)\n\s*\);",
        sql,
        re.S,
    )
    assert block is not None
    columns = {line.strip().split()[0] for line in block.group(1).splitlines() if line.strip()}
    assert columns == {
        "id",
        "token",
        "team_id",
        "uploaded_by",
        "drive_file_id",
        "name",
        "mime_type",
        "size",
        "storage_path",
        "created_at",
    }
    assert "unique" in block.group(1)

    # Upgrades from 0001/0002 get the same columns via idempotent additions.
    for column, definition in (
        ("token", "text not null unique"),
        ("team_id", "uuid not null references public.teams(id) on delete cascade"),
        ("uploaded_by", "uuid references public.users(id) on delete restrict"),
        ("drive_file_id", "text not null default ''"),
        ("name", "text not null default 'attachment'"),
        ("mime_type", "text not null default 'application/octet-stream'"),
        ("size", "integer not null default 0"),
        ("storage_path", "text"),
        ("created_at", "timestamptz not null default now()"),
    ):
        assert (
            f"alter table public.attachments add column if not exists {column} {definition};"
            in sql
        ), column

    assert re.search(
        r"create\s+unique\s+index\s+if\s+not\s+exists\s+attachments_token_unique\s+"
        r"on\s+public\.attachments\s*\(\s*token\s*\)",
        sql,
    )
    assert "drop policy if exists attachments_no_direct_access" in sql
    assert "create policy attachments_no_direct_access" in sql
    assert "using (false) with check (false)" in sql


def test_final_migration_has_fks_indexes_and_rls_on_all_app_tables():
    sql = (MIGRATIONS / "0003_production.sql").read_text(encoding="utf-8").lower()
    declared = set(re.findall(r"create\s+table\s+if\s+not\s+exists\s+public\.(\w+)", sql))
    rls = set(re.findall(r"alter\s+table\s+public\.(\w+)\s+enable\s+row\s+level\s+security", sql))
    assert declared <= rls, declared - rls
    assert "references public.teams(id)" in sql
    assert "references public.users(id)" in sql
    for column in ("team_id", "gig_id", "group_id", "user_id", "token"):
        assert re.search(rf"create\s+index\s+if\s+not\s+exists\s+\w+_?\w*\s+on\s+public\.\w+\s*\([^)]*\b{column}\b", sql), column


def test_final_migration_covers_service_table_names():
    sql_files = (MIGRATIONS / "0003_production.sql", MIGRATIONS / "0004_issue2_drive_guide.sql")
    declared = set()
    for path in sql_files:
        declared.update(re.findall(r"create\s+table\s+if\s+not\s+exists\s+public\.(\w+)", path.read_text(encoding="utf-8").lower()))
    used = set()
    for path in (BACKEND / "app").rglob("*.py"):
        used.update(re.findall(r'\.table\(["\'](\w+)["\']\)', path.read_text(encoding="utf-8")))
    assert used <= declared, used - declared


def test_settings_have_no_offline_fallback(clean_env):
    import importlib.util

    from app import db

    assert not hasattr(Settings, "model_fields") or (
        "demo_mode" not in Settings.model_fields
        and "demo_db_path" not in Settings.model_fields
    )
    assert not hasattr(db, "DemoStore")
    assert importlib.util.find_spec("app.demo_store") is None
    assert importlib.util.find_spec("app.auth_demo") is None


def test_production_app_mounts_every_api_router(client):
    from app.config import Settings
    from app.main import create_app

    app = create_app(override_settings=Settings(), override_client=client)
    paths = set(app.openapi()["paths"])
    for expected in (
        "/api/health",
        "/api/auth/google",
        "/api/attachments",
        "/api/teams",
        "/api/teams/mine",
        "/api/teams/{team_id}/roles",
        "/api/teams/{team_id}/categories",
        "/api/gigs",
        "/api/leaderboard",
        "/api/showcase",
    ):
        assert expected in paths, expected
    assert "/api/auth/login" not in paths
