from pydantic_settings import BaseSettings, SettingsConfigDict
from functools import lru_cache
from typing import Literal


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # ── App ───────────────────────────────────────────────────────────────────
    app_env: Literal["development", "staging", "production"] = "development"
    app_name: str = "POA Title Backend"
    app_version: str = "1.0.0"
    port: int = 8000
    debug: bool = True

    @property
    def is_dev(self) -> bool:
        return self.app_env == "development"

    @property
    def is_prod(self) -> bool:
        return self.app_env == "production"

    # ── Database ──────────────────────────────────────────────────────────────
    database_url: str = "postgresql+asyncpg://postgres:password@localhost:5432/poa_title_dev"
    database_sync_url: str = "postgresql://postgres:password@localhost:5432/poa_title_dev"

    # ── Redis ─────────────────────────────────────────────────────────────────
    redis_url: str = "redis://localhost:6379/0"
    celery_broker_url: str = "redis://localhost:6379/1"
    celery_result_backend: str = "redis://localhost:6379/2"

    # ── Security ──────────────────────────────────────────────────────────────
    api_key_header: str = "x-api-key"
    secret_key: str = "change-me-in-production"

    # ── Queue ─────────────────────────────────────────────────────────────────
    queue_max_retries: int = 3
    queue_retry_backoff: int = 300

    # ── AWS ───────────────────────────────────────────────────────────────────
    aws_region: str = "us-east-1"
    aws_access_key_id: str = ""
    aws_secret_access_key: str = ""
    aws_s3_bucket: str = "poa-title-documents"

    # ── Rate Limiting ─────────────────────────────────────────────────────────
    rate_limit_per_minute: int = 60

    # ── SMTP Email ────────────────────────────────────────────────────────────
    smtp_host: str = "smtp.gmail.com"
    smtp_port: int = 587
    smtp_email: str = ""
    smtp_password: str = ""
    smtp_from_name: str = "POA Title"
    # Temp addresses — update when Annie/Chris confirm
    poa_title_inbound_email: str = "ykamit.teqmavens@gmail.com"
    applega_document_email: str = "ykamit@teqmavens.com"

    # ── Applega CRM ───────────────────────────────────────────────────────────
    # Set when Chris delivers the API. Leave empty to skip writeback silently.
    applega_base_url: str = ""
    applega_api_key: str = ""

    # ── Claude AI ─────────────────────────────────────────────────────────────
    anthropic_api_key: str = ""
    claude_model: str = "claude-sonnet-4-6"
    claude_max_tokens: int = 4096
    claude_ocr_char_limit: int = 60000

    # ── NFC PDF output ────────────────────────────────────────────────────────
    nfc_output_dir: str = "nfc_pdfs"

    # ── Logging ───────────────────────────────────────────────────────────────
    log_level: str = "INFO"
    log_dir: str = "logs"


@lru_cache()
def get_settings() -> Settings:
    return Settings()
