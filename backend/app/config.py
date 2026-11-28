from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="QB_")

    demo_mode: bool = False
    demo_db_path: str = "data/questboard.db"

    # Optional only so demo mode can run with no Supabase environment at all.
    # Outside demo mode these are mandatory (validator below); no silent fallback.
    supabase_url: str | None = None
    supabase_service_key: str | None = None
    jwt_secret: str | None = None

    @model_validator(mode="after")
    def require_supabase_outside_demo(self) -> "Settings":
        if not self.demo_mode:
            missing = [
                name
                for name in ("supabase_url", "supabase_service_key", "jwt_secret")
                if not getattr(self, name)
            ]
            if missing:
                names = ", ".join(f"QB_{name.upper()}" for name in missing)
                raise ValueError(f"Non-demo mode requires {names}")
        return self


settings = Settings()
