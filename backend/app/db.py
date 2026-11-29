"""Supabase service-role client selection.

Production wraps the real Supabase client so every query result supports both
the ``result["data"]`` convention used by the services and supabase-py's
``result.data`` APIResponse shape. There is no file-backed fallback.
"""

from typing import Any

from supabase import Client

from .supabase_client import get_production_client


class ResultProxy:
    """Make supabase-py APIResponse and plain dicts interchangeable."""

    def __init__(self, raw: Any) -> None:
        self.raw = raw

    @property
    def data(self) -> Any:
        if hasattr(self.raw, "data"):
            return self.raw.data
        return self.raw.get("data") if isinstance(self.raw, dict) else None

    def __getitem__(self, key: str) -> Any:
        if key == "data":
            return self.data
        return self.raw[key]

    def get(self, key: str, default: Any = None) -> Any:
        if key == "data":
            return self.data
        return self.raw.get(key, default) if isinstance(self.raw, dict) else getattr(self.raw, key, default)


class BuilderProxy:
    """Forward fluent builder calls and normalise ``execute()`` results."""

    def __init__(self, builder: Any) -> None:
        object.__setattr__(self, "_builder", builder)

    def __getattr__(self, name: str) -> Any:
        value = getattr(self._builder, name)
        if name == "execute":
            def execute(*args: Any, **kwargs: Any) -> ResultProxy:
                return ResultProxy(value(*args, **kwargs))
            return execute
        if callable(value):
            def call(*args: Any, **kwargs: Any) -> Any:
                out = value(*args, **kwargs)
                return BuilderProxy(out) if out is self._builder or hasattr(out, "execute") else out
            return call
        return value


class ClientProxy:
    """Supabase client facade with compatible result shapes."""

    def __init__(self, client: Client) -> None:
        object.__setattr__(self, "_client", client)

    def table(self, name: str) -> BuilderProxy:
        return BuilderProxy(self._client.table(name))

    def __getattr__(self, name: str) -> Any:
        return getattr(self._client, name)


def get_client() -> ClientProxy:
    """Return the real service-role Supabase client behind a result-shape proxy.

    ``get_production_client()`` raises on missing credentials, so there is no
    silent fallback path and no caller can accidentally get an anon client.
    """
    return ClientProxy(get_production_client())
