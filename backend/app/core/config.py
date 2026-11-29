import os
from typing import List, Union
from pydantic import AnyHttpUrl, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from app.core.testing_environment import validate_test_settings


class Settings(BaseSettings):
    PROJECT_NAME: str = "Ariel University Teaching Platform"
    ENVIRONMENT: str = "development"
    DEBUG: bool = True

    # Security & Tokens
    SECRET_KEY: str = "ariel-university-dev-secret-key-please-change-in-production"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 1440  # 24 hours

    # Server-Side Designated Project Owners (Superusers)
    PROJECT_OWNER_EMAILS_STR: str = "sagi_yos.azuz@msmail.ariel.ac.il,liel.avidor@msmail.ariel.ac.il"

    # Database Settings
    POSTGRES_SERVER: str = "postgres"
    POSTGRES_PORT: int = 5432
    POSTGRES_USER: str = "app_user"
    POSTGRES_PASSWORD: str = "app_password"
    POSTGRES_DB: str = "teaching_platform"
    DATABASE_URL: str = ""
    DATABASE_SYNC_URL: str = ""

    # Redis Cache & Background Queue
    REDIS_HOST: str = "redis"
    REDIS_PORT: int = 6379
    REDIS_URL: str = "redis://redis:6379/0"

    # MinIO Storage
    MINIO_ENDPOINT: str = "minio:9000"
    MINIO_ROOT_USER: str = "minioadmin"
    MINIO_ROOT_PASSWORD: str = "minioadmin"
    MINIO_BUCKET: str = "teaching-platform-files"
    MINIO_USE_SSL: bool = False

    # AI Provider
    AI_PROVIDER: str = "deterministic_mock"

    # CORS
    CORS_ORIGINS: List[str] = [
        "http://localhost:3000",
        "http://localhost:5173",
        "http://127.0.0.1:3000",
        "http://127.0.0.1:5173",
    ]

    def __init__(self, **values):
        # Constructor values take precedence over process environment values.
        # Decide before BaseSettings loads any dotenv source, and prevent a
        # caller-supplied dotenv path from being used for test settings.
        effective_environment = values.get("ENVIRONMENT", os.environ.get("ENVIRONMENT"))
        if effective_environment == "test":
            values["_env_file"] = None
        super().__init__(**values)

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="allow",
    )

    @model_validator(mode="after")
    def reject_unsafe_test_targets(self):
        # Test mode is never allowed to inherit the normal development target.
        # pytest's early conftest additionally requires these settings to be
        # explicit process environment variables rather than .env fallbacks.
        if self.ENVIRONMENT == "test":
            validate_test_settings(
                {
                    "ENVIRONMENT": self.ENVIRONMENT,
                    "PROJECT_OWNER_EMAILS_STR": self.PROJECT_OWNER_EMAILS_STR,
                    "POSTGRES_SERVER": self.POSTGRES_SERVER,
                    "POSTGRES_PORT": self.POSTGRES_PORT,
                    "POSTGRES_USER": self.POSTGRES_USER,
                    "POSTGRES_PASSWORD": self.POSTGRES_PASSWORD,
                    "POSTGRES_DB": self.POSTGRES_DB,
                    "DATABASE_URL": self.DATABASE_URL,
                    "DATABASE_SYNC_URL": self.DATABASE_SYNC_URL,
                    "REDIS_HOST": self.REDIS_HOST,
                    "REDIS_PORT": self.REDIS_PORT,
                    "REDIS_URL": self.REDIS_URL,
                    "MINIO_ENDPOINT": self.MINIO_ENDPOINT,
                    "MINIO_ROOT_USER": self.MINIO_ROOT_USER,
                    "MINIO_ROOT_PASSWORD": self.MINIO_ROOT_PASSWORD,
                    "MINIO_BUCKET": self.MINIO_BUCKET,
                    "SECRET_KEY": self.SECRET_KEY,
                }
            )
        return self

    def get_database_url(self) -> str:
        if self.DATABASE_URL:
            return self.DATABASE_URL
        return f"postgresql+asyncpg://{self.POSTGRES_USER}:{self.POSTGRES_PASSWORD}@{self.POSTGRES_SERVER}:{self.POSTGRES_PORT}/{self.POSTGRES_DB}"

    def get_sync_database_url(self) -> str:
        if self.DATABASE_SYNC_URL:
            return self.DATABASE_SYNC_URL
        return f"postgresql://{self.POSTGRES_USER}:{self.POSTGRES_PASSWORD}@{self.POSTGRES_SERVER}:{self.POSTGRES_PORT}/{self.POSTGRES_DB}"

    @property
    def project_owner_emails(self) -> List[str]:
        raw = os.getenv("PROJECT_OWNER_EMAILS", self.PROJECT_OWNER_EMAILS_STR)
        return [e.strip().lower() for e in raw.split(",") if e.strip()]

    def is_project_owner(self, email: str) -> bool:
        if not email:
            return False
        return email.strip().lower() in self.project_owner_emails


settings = Settings()
