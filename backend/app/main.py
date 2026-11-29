from typing import Any

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from supabase import Client

from . import auth_google
from .config import Settings, settings
from .db import get_client
from .routers import include_routers


class GoogleTokenRequest(BaseModel):
    id_token: str
    nonce: str | None = None


def create_app(
    override_settings: Settings | Any | None = None,
    override_client: Client | Any | None = None,
) -> FastAPI:
    app = FastAPI(title="Questboard")
    app.state.settings = override_settings or settings
    app.state.client = override_client or get_client()
    include_routers(app)

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/api/auth/google")
    def google_login(payload: GoogleTokenRequest) -> dict:
        """Exchange a Google-verified ID token for the app's normal JWT."""
        result = auth_google.exchange_id_token(
            app.state.client,
            payload.id_token,
            nonce=payload.nonce,
            secret=getattr(app.state.settings, "jwt_secret", None),
        )
        if result is None:
            raise HTTPException(status_code=401, detail="invalid google token")
        return result

    return app


app = create_app()
