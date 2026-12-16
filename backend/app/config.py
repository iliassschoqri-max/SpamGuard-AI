"""Central application configuration.

All secrets are read from environment variables (or a local ``.env`` file).
Nothing sensitive is ever hard-coded for production: the defaults below are
development-only values and are flagged as such.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[1]
PROJECT_DIR = BACKEND_DIR.parent
ARTIFACTS_DIR = BACKEND_DIR / "app" / "ml" / "artifacts"


def resolve_sqlite_url(url: str, *, base_dir: Path = PROJECT_DIR) -> str:
    """Resolve relative SQLite URLs against a stable project root.

    This prevents CWD-dependent behavior (e.g. running uvicorn from ``backend/``
    vs repository root) and avoids accidentally creating a second empty DB.
    Non-SQLite URLs and special SQLite URLs are returned unchanged.
    """
    prefix = "sqlite:///"
    if not isinstance(url, str) or not url.startswith(prefix):
        return url

    raw_path = url[len(prefix):]
    # Keep in-memory / URI-style sqlite targets untouched.
    if raw_path in {":memory:", ""} or raw_path.startswith("file:"):
        return url

    # ``sqlite:////abs/path`` (4 slashes) is an absolute POSIX path.
    if url.startswith("sqlite:////"):
        return url

    path = Path(raw_path)
    if path.is_absolute():
        return prefix + path.resolve().as_posix()

    # Relative paths are resolved from the repository root (stable anchor).
    return prefix + (base_dir / path).resolve().as_posix()


def sqlite_file_path_from_url(url: str) -> Path | None:
    prefix = "sqlite:///"
    if not isinstance(url, str) or not url.startswith(prefix):
        return None
    raw_path = url[len(prefix):]
    if raw_path in {":memory:", ""} or raw_path.startswith("file:"):
        return None
    if url.startswith("sqlite:////"):
        return Path("/" + raw_path.lstrip("/"))
    return Path(raw_path)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(str(PROJECT_DIR / ".env"), str(BACKEND_DIR / ".env")),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # --- Application ---
    app_name: str = "SpamGuard AI"
    app_version: str = "3.2.0"
    environment: str = "development"
    api_prefix: str = "/api"
    frontend_url: str = "http://localhost:5173"

    # --- Security ---
    # DEV ONLY defaults. Override with strong random values in production.
    secret_key: str = "dev-insecure-secret-key-change-me"
    jwt_secret: str = "dev-insecure-jwt-secret-change-me"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 60 * 24
    # Fernet key (base64, 32 bytes). DEV ONLY default.
    encryption_key: str = "yn9tD0k2Qm3xW8s3o8cQ0m6w6mQm1W2b3n4p5r6s7t8="
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # --- Database ---
    database_url: str = f"sqlite:///{(BACKEND_DIR / 'spamguard.db').as_posix()}"

    @field_validator("database_url", mode="before")
    @classmethod
    def _normalize_database_url(cls, value: object) -> object:
        if isinstance(value, str) and value:
            return resolve_sqlite_url(value, base_dir=PROJECT_DIR)
        return value

    # --- Gmail OAuth (optional, configure to enable live Gmail) ---
    gmail_client_id: str = ""
    gmail_client_secret: str = ""
    gmail_redirect_uri: str = "http://localhost:8000/api/auth/gmail/callback"
    gmail_pubsub_topic: str = ""
    # gmail.modify is required for read + manual label actions (archive/spam/trash/inbox).
    gmail_scopes: str = "https://www.googleapis.com/auth/gmail.modify"
    # Pub/Sub push hardening (recommended in production).
    gmail_pubsub_oidc_audience: str = ""  # expected audience, usually the public webhook URL
    gmail_pubsub_oidc_service_account: str = ""  # optional: expected service account email
    gmail_pubsub_verification_token: str = ""  # optional fallback token (?token=...)
    gmail_watch_label_ids: str = "INBOX"
    gmail_sync_interval_seconds: int = 120  # safety-net catch-up sync
    gmail_watch_renew_minutes: int = 60  # how often to check/renew watch

    # --- SMS Gateway (generic) ---
    sms_provider: str = "mock-gateway"
    sms_webhook_secret: str = "dev-sms-webhook-secret-change-me"
    sms_signature_header: str = "x-spamguard-signature"

    # --- ML ---
    ml_artifacts_dir: str = str(ARTIFACTS_DIR)
    mlflow_tracking_uri: str = f"sqlite:///{(PROJECT_DIR / 'mlflow.db').as_posix()}"

    # --- Import limits / retention ---
    max_import_size_mb: int = 10
    max_import_rows: int = 5000
    retention_days: int = 90

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def gmail_scope_list(self) -> list[str]:
        return [s.strip() for s in self.gmail_scopes.split(",") if s.strip()]

    @property
    def gmail_configured(self) -> bool:
        return bool(self.gmail_client_id and self.gmail_client_secret)


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
