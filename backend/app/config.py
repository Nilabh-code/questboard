"""Production configuration.

Both the bare deployment variables (``SUPABASE_URL``,
``SUPABASE_SERVICE_ROLE_KEY``, ...) and the older ``QB_``-prefixed names are
accepted. Secrets are read from the process environment only: nothing here is
written to disk, logged or exposed to the browser.

Missing Supabase credentials are a hard startup error. There is no SQLite
fallback and no demo credential.
"""

from pydantic import AliasChoices, Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def _env(*names: str) -> AliasChoices:
    """Accept the deployment name first, then the legacy QB_ name."""
    return AliasChoices(*names)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="QB_", populate_by_name=True)

    # Supabase service-role credentials: server-side only. Missing values are a
    # hard startup error; there is no offline or file-backed fallback.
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

    # Google sign-in only. Drive never uses an application-wide client: each
    # team supplies its own OAuth client at creation and it is stored in a
    # private per-team file (never in the database or the browser).
    google_client_id: str | None = Field(
        default=None, validation_alias=_env("GOOGLE_CLIENT_ID", "QB_GOOGLE_CLIENT_ID")
    )
    # Server-side root for per-team OAuth client/token files. Relative paths
    # resolve against the server's working directory; the directory is
    # gitignored and every file is written privately (0600) and atomically.
    drive_token_dir: str = Field(
        default=".tokens", validation_alias=_env("QB_DRIVE_TOKEN_DIR", "DRIVE_TOKEN_DIR")
    )
    # No host-specific default: when unset, the callback URL is derived from
    # the incoming request, so one build works on any host or root path.
    drive_oauth_redirect_uri: str | None = Field(
        default=None,
        validation_alias=_env("DRIVE_OAUTH_REDIRECT_URI", "QB_DRIVE_OAUTH_REDIRECT_URI"),
    )

    @property
    def supabase_service_role_key(self) -> str | None:
        """Deployment-name alias for the service-role key."""
        return self.supabase_service_key

    @model_validator(mode="after")
    def require_production_credentials(self) -> "Settings":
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
