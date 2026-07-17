from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "需求预测与库存控制系统"
    api_prefix: str = "/api/v1"
    database_url: str = "postgresql+psycopg://inventory_app:change-me@database:5432/inventory_control"
    jwt_secret: str = "development-only-secret-change-me"
    jwt_expire_minutes: int = 480
    admin_username: str = "admin"
    admin_password: str = "change-this-on-first-run"
    admin_display_name: str = "系统管理员"
    cors_origins: str = "http://localhost:5173,http://localhost:8080"
    template_dir: Path = Path("templates")
    storage_dir: Path = Path("storage")

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @property
    def cors_origin_list(self) -> list[str]:
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()

