from supabase import Client, create_client

from .config import settings
from .demo_store import DemoStore


def get_client() -> Client | DemoStore:
    """Demo mode returns the file-backed SQLite client; no network calls at all.

    Otherwise build the real Supabase service-role client (key stays server-side).
    """
    if settings.demo_mode:
        return DemoStore(settings.demo_db_path)
    return create_client(settings.supabase_url, settings.supabase_service_key)
