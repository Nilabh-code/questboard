from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from supabase import Client

from . import auth_demo, auth_google
from .config import Settings, settings
from .db import get_client
from .demo_store import DemoStore
from .routers import include_routers


class LoginRequest(BaseModel):
    user_id: str
    password: str


class GoogleTokenRequest(BaseModel):
    id_token: str


def create_app(
    override_settings: Settings | None = None,
    override_client: Client | DemoStore | None = None,
) -> FastAPI:
    app = FastAPI(title="Questboard")
    app.state.settings = override_settings or settings
    app.state.client = override_client or get_client()
    include_routers(app)

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/api/auth/login")
    def login(payload: LoginRequest) -> dict:
        result = auth_demo.login(
            app.state.client, payload.user_id, payload.password
        )
        if result is None:
            raise HTTPException(status_code=401, detail="invalid credentials")
        return result

    @app.post("/api/auth/google")
    def google_login(payload: GoogleTokenRequest) -> dict:
        """Exchange a verified Google ID token for a Questboard demo token."""
        result = auth_google.exchange_id_token(app.state.client, payload.id_token)
        if result is None:
            raise HTTPException(status_code=401, detail="invalid google token")
        return result

    return app


app = create_app()
