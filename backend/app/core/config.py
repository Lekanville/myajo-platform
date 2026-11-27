import os
from pathlib import Path
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict

# Base directory for the MyAjo project
BASE_DIR = Path(__file__).resolve().parent.parent.parent.parent


class Settings(BaseSettings):
    DATABASE_URL: str = (
        "postgresql+asyncpg://postgres:postgres@localhost:5432/myajo"
    )

    # Security & JWT Configuration
    SECRET_KEY: str = "myajo_jwt_secret_key_change_in_production_min32chars"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24  # 1 day

    # CORS Configuration
    CORS_ORIGINS: List[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]

    model_config = SettingsConfigDict(
        env_file=(
            str(BASE_DIR / ".env"),
            ".env",
            "MyAjo/.env",
            "../.env",
        ),
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
