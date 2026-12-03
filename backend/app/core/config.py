import os
from pathlib import Path
from typing import List, Literal
from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Base directory for the MyAjo project
BASE_DIR = Path(__file__).resolve().parent.parent.parent.parent


class Settings(BaseSettings):
    ENVIRONMENT: Literal["development", "staging", "production", "testing"] = (
        "development"
    )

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

    @model_validator(mode="after")
    def validate_security(self) -> "Settings":
        """Enforce strict production security guarantees.

        In production or staging environments:
        - SECRET_KEY must not use default or trivially guessable values.
        - SECRET_KEY must meet minimum length requirements (>= 32 chars).
        - DATABASE_URL must not contain default development credentials or local loopback hosts.
        """
        if self.ENVIRONMENT in ("production", "staging"):
            insecure_secret_keys = {
                "myajo_jwt_secret_key_change_in_production_min32chars",
                "secret",
                "changeme",
                "password",
                "admin",
            }
            if self.SECRET_KEY in insecure_secret_keys:
                raise ValueError(
                    f"Insecure default SECRET_KEY detected in {self.ENVIRONMENT} environment. "
                    "You must provide a cryptographically secure, random SECRET_KEY (minimum 32 characters)."
                )

            if len(self.SECRET_KEY) < 32:
                raise ValueError(
                    f"SECRET_KEY is too short ({len(self.SECRET_KEY)} characters) for {self.ENVIRONMENT}. "
                    "It must be at least 32 characters long."
                )

            insecure_db_patterns = [
                ":postgres@",
                ":password@",
                ":admin@",
                ":123456@",
                "@localhost",
                "@127.0.0.1",
            ]
            for pattern in insecure_db_patterns:
                if pattern in self.DATABASE_URL:
                    raise ValueError(
                        f"Insecure database pattern '{pattern}' detected in DATABASE_URL for {self.ENVIRONMENT} environment. "
                        "Production and staging databases must use strong, unique credentials and dedicated hosts."
                    )

        return self


settings = Settings()
