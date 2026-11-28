from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="QB_")

    supabase_url: str
    supabase_service_key: str
    jwt_secret: str


settings = Settings()
