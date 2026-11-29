"""Supabase production client factory.

The only supported production path is a real supabase-py client authenticated
with the server-side service-role key. Missing credentials are a hard error:
never fall back to SQLite, demo credentials or a public/anon client.
"""

from typing import Any

from supabase import Client, create_client

from .config import settings

__all__ = ["get_production_client", "production_credentials"]


def production_credentials(config: Any | None = None) -> tuple[str, str]:
    """Return (url, service-role key) or raise if either is missing."""
    cfg = config if config is not None else settings
    url = str(getattr(cfg, "supabase_url", "") or "").strip()
    key = str(getattr(cfg, "supabase_service_role_key", None) or "").strip()
    if not key:
        key = str(getattr(cfg, "supabase_service_key", "") or "").strip()

    missing = []
    if not url:
        missing.append("SUPABASE_URL")
    if not key:
        missing.append("SUPABASE_SERVICE_ROLE_KEY")
    if missing:
        raise RuntimeError(f"Production startup requires {', '.join(missing)}")
    return url, key


def get_production_client(config: Any | None = None) -> Client:
    """Build the service-role Supabase client used by all production services."""
    url, key = production_credentials(config)
    return create_client(url, key)
