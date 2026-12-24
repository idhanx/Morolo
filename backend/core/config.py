"""Application configuration using pydantic-settings."""

import logging

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

logger = logging.getLogger(__name__)

# Values published in this repository at some point; never acceptable as a real secret.
_KNOWN_SECRETS = {
    "",
    "change-this-secret-key-in-production",
    "your-secret-key-change-this-in-production",
}


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", case_sensitive=False, extra="ignore"
    )

    # Database, Redis and Celery (Celery falls back to REDIS_URL)
    DATABASE_URL: str = "postgresql+asyncpg://morolo:morolo_password@localhost:5432/morolo_db"
    REDIS_URL: str = "redis://localhost:6379/0"
    CELERY_BROKER_URL: str = ""
    CELERY_RESULT_BACKEND: str = ""
    # Run jobs inside the API process; for single-container demos and tests only.
    CELERY_TASK_ALWAYS_EAGER: bool = False

    # Storage: "minio" or "local"
    STORAGE_BACKEND: str = "minio"
    MINIO_ENDPOINT: str = "localhost:9000"
    MINIO_ACCESS_KEY: str = "minioadmin"
    MINIO_SECRET_KEY: str = "minioadmin"
    MINIO_BUCKET: str = "morolo-documents"
    MINIO_SECURE: bool = False
    LOCAL_STORAGE_PATH: str = "./storage"

    # OpenMetadata (optional; off unless OM_TOKEN is set)
    OM_HOST: str = "http://localhost:8585"
    OM_TOKEN: str = ""
    CIRCUIT_BREAKER_FAIL_MAX: int = 5
    CIRCUIT_BREAKER_RESET_TIMEOUT: int = 60

    # Authentication
    JWT_SECRET_KEY: str = ""
    JWT_ALGORITHM: str = "HS256"
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    ALLOW_REGISTRATION: bool = True
    # Guest sign-in and built-in samples only; uploads are refused.
    DEMO_MODE: bool = False

    # Upload limits
    MAX_FILE_SIZE_PDF: int = 10 * 1024 * 1024
    MAX_FILE_SIZE_IMAGE: int = 5 * 1024 * 1024
    MAX_FILE_SIZE_DOCX: int = 10 * 1024 * 1024
    MAX_PDF_PAGES: int = 50

    # OCR and detection
    OCR_CHAR_THRESHOLD: int = 100
    OCR_LANGUAGES: str = "eng+hin"
    TESSERACT_CMD: str = "tesseract"
    SPACY_MODEL: str = "en_core_web_sm"
    PII_CONFIDENCE_THRESHOLD: float = 0.7

    # Rate limiting (storage falls back to REDIS_URL)
    RATE_LIMIT_UPLOADS_PER_MINUTE: int = 10
    RATE_LIMIT_STATUS_PER_MINUTE: int = 100
    RATE_LIMIT_STORAGE: str = ""

    FRONTEND_ORIGIN: str = "http://localhost:3000"
    DEBUG: bool = False
    LOG_LEVEL: str = "INFO"

    @model_validator(mode="after")
    def finish(self) -> "Settings":
        """Fill derived values and refuse to run with a missing or published secret."""
        # Hosting platforms hand out postgres:// or postgresql:// URLs
        scheme, _, rest = self.DATABASE_URL.partition("://")
        if scheme in ("postgres", "postgresql"):
            self.DATABASE_URL = f"postgresql+asyncpg://{rest}"
        self.CELERY_BROKER_URL = self.CELERY_BROKER_URL or self.REDIS_URL
        self.CELERY_RESULT_BACKEND = self.CELERY_RESULT_BACKEND or self.REDIS_URL
        self.RATE_LIMIT_STORAGE = self.RATE_LIMIT_STORAGE or self.REDIS_URL
        if self.JWT_SECRET_KEY in _KNOWN_SECRETS or len(self.JWT_SECRET_KEY) < 32:
            raise ValueError(
                "JWT_SECRET_KEY must be a private value of at least 32 characters. "
                "Generate one with: openssl rand -hex 32"
            )
        return self


settings = Settings()
