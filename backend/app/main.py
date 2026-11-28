from fastapi import FastAPI
from supabase import Client

from .config import Settings, settings
from .db import get_client


def create_app(
    override_settings: Settings | None = None,
    override_client: Client | None = None,
) -> FastAPI:
    app = FastAPI(title="Questboard")
    app.state.settings = override_settings or settings
    app.state.client = override_client or get_client()

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app()
