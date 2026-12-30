from functools import lru_cache
from pathlib import Path
from typing import List, Optional
import os

from pydantic_settings import BaseSettings, SettingsConfigDict


REPO_ROOT = Path(__file__).resolve().parents[2]
LEGACY_DATA_DIR = Path(__file__).resolve().parents[1] / "data"


def default_data_dir() -> str:
    xdg = os.environ.get("XDG_DATA_HOME")
    if xdg:
        return str(Path(xdg) / "tradingapp-ri")
    return str(Path.home() / ".local" / "share" / "tradingapp-ri")


class Settings(BaseSettings):
    app_name: str = "TradingAPP_Ri API"
    app_version: str = "0.1.0"
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"
    host: str = "127.0.0.1"
    port: int = 8000
    log_level: str = "INFO"
    auth_secret: str = ""
    credentials_encryption_key: str = ""
    data_dir: str = ""
    app_username: str = ""
    app_password: str = ""
    auth_token_ttl_seconds: int = 60 * 60 * 12

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    def cors_origin_list(self) -> List[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    def resolved_data_dir(self) -> Path:
        raw = self.data_dir.strip() or default_data_dir()
        return Path(raw).expanduser().resolve()


class ConfigurationError(RuntimeError):
    """Raised when required runtime configuration is missing or invalid."""


def _require_secret(name: str, value: str, min_length: int) -> str:
    cleaned = (value or "").strip()
    if len(cleaned) < min_length:
        raise ConfigurationError(f"{name} must be set to a value of at least {min_length} characters")
    return cleaned


def validate_runtime_settings(settings: Optional[Settings] = None) -> Settings:
    settings = settings or get_settings()
    _require_secret("AUTH_SECRET", settings.auth_secret, 32)
    key = _require_secret("CREDENTIALS_ENCRYPTION_KEY", settings.credentials_encryption_key, 32)

    try:
        from cryptography.fernet import Fernet

        Fernet(key.encode("utf-8"))
    except Exception as exc:
        raise ConfigurationError("CREDENTIALS_ENCRYPTION_KEY must be a valid Fernet key") from exc

    data_dir = settings.resolved_data_dir()
    try:
        data_dir.relative_to(REPO_ROOT)
    except ValueError:
        pass
    else:
        raise ConfigurationError("DATA_DIR must be outside the application checkout")

    return settings


@lru_cache
def get_settings() -> Settings:
    return Settings()
