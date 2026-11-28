from supabase import Client, create_client

from .config import settings


def get_client() -> Client:
    """Service-role client; the key stays on the server and never reaches the browser."""
    return create_client(settings.supabase_url, settings.supabase_service_key)
