"""Production configuration.

Both the bare deployment variables (``SUPABASE_URL``,
``SUPABASE_SERVICE_ROLE_KEY``, ...) and the older ``QB_``-prefixed names are
accepted. Secrets are read from the process environment only: nothing here is
written to disk, logged or exposed to the browser.

Outside the explicit offline-test flag, missing Supabase credentials are a hard
startup error. There is no silent SQLite fallback and no demo credential.
"""

from pydantic import AliasChoices, Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def _env(*names: str) -> AliasChoices:
    """Accept the deployment name first, then the legacy QB_ name."""
    return AliasChoices(*names)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="QB_", populate_by_name=True)

    # Offline/test-only escape hatch. Never set in production deployments.
    demo_mode: bool = Field(
        default=False, validation_alias=_env("QB_DEMO_MODE", "DEMO_MODE")
    )
    demo_db_path: str = Field(
        default="data/questboard.db",
        validation_alias=_env("QB_DEMO_DB_PATH", "DEMO_DB_PATH"),
    )

    # Supabase service-role credentials: server-side only.
    supabase_url: str | None = Field(
        default=None, validation_alias=_env("SUPABASE_URL", "QB_SUPABASE_URL")
    )
    supabase_service_key: str | None = Field(
        default=None,
        validation_alias=_env(
            "SUPABASE_SERVICE_ROLE_KEY",
            "SUPABASE_SERVICE_KEY",
            "QB_SUPABASE_SERVICE_KEY",
        ),
    )
    jwt_secret: str | None = Field(
        default=None, validation_alias=_env("JWT_SECRET", "QB_JWT_SECRET")
    )

    # Google/Drive credentials: server-side only. Drive is a private backend
    # store; no Drive URL, file id or folder id is ever sent to a student.
    google_client_id: str | None = Field(
        default=None, validation_alias=_env("GOOGLE_CLIENT_ID", "QB_GOOGLE_CLIENT_ID")
    )
    google_drive_service_account_json: str | None = Field(
        default=None,
        validation_alias=_env(
            "GOOGLE_DRIVE_SERVICE_ACCOUNT_JSON",
            "QB_GOOGLE_DRIVE_SERVICE_ACCOUNT_JSON",
        ),
    )
    google_drive_folder_id: str | None = Field(
        default=None,
        validation_alias=_env("GOOGLE_DRIVE_FOLDER_ID", "QB_GOOGLE_DRIVE_FOLDER_ID"),
    )

    @property
    def supabase_service_role_key(self) -> str | None:
        """Deployment-name alias for the service-role key."""
        return self.supabase_service_key

    @model_validator(mode="after")
    def require_supabase_outside_demo(self) -> "Settings":
        if not self.demo_mode:
            required = {
                "supabase_url": ("SUPABASE_URL", "QB_SUPABASE_URL"),
                "supabase_service_key": (
                    "SUPABASE_SERVICE_ROLE_KEY",
                    "QB_SUPABASE_SERVICE_KEY",
                ),
                "jwt_secret": ("JWT_SECRET", "QB_JWT_SECRET"),
            }
            missing = [
                "/".join(required[name]) for name in required if not getattr(self, name)
            ]
            if missing:
                raise ValueError(f"Production startup requires {', '.join(missing)}")
        return self


settings = Settings()
