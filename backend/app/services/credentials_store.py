"""
Encrypted brokerage credential storage outside the application checkout.
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from threading import Lock
from typing import Any, Dict, Optional
from urllib.parse import urlparse
import json
import logging
import os

from cryptography.fernet import Fernet, InvalidToken

from app.settings import LEGACY_DATA_DIR, get_settings

logger = logging.getLogger(__name__)

ALLOWED_BROKER_HOSTS = frozenset({"api.etoro.com", "public-api.etoro.com"})
LEGACY_CREDENTIALS_FILE = LEGACY_DATA_DIR / "etoro_credentials.json"


def validate_broker_base_url(base_url: str) -> str:
    cleaned = (base_url or "").strip()
    parsed = urlparse(cleaned)
    if parsed.scheme != "https":
        raise ValueError("base_url must use HTTPS")
    if parsed.username or parsed.password:
        raise ValueError("base_url must not include credentials")
    host = (parsed.hostname or "").lower()
    if host not in ALLOWED_BROKER_HOSTS:
        raise ValueError("base_url host is not allowed")
    if parsed.port not in (None, 443):
        raise ValueError("base_url must use the default HTTPS port")
    path = parsed.path or ""
    if parsed.query or parsed.fragment:
        raise ValueError("base_url must not include a query or fragment")
    normalized = f"https://{host}{path}".rstrip("/")
    return normalized or f"https://{host}"


class CredentialsStore:
    def __init__(self, data_dir: Optional[Path] = None) -> None:
        self._lock = Lock()
        settings = get_settings()
        self._data_dir = Path(data_dir) if data_dir else settings.resolved_data_dir()
        self._file_path = self._data_dir / "credentials.enc"
        self._fernet = Fernet(settings.credentials_encryption_key.encode("utf-8"))

    def _ensure_dir(self) -> None:
        self._data_dir.mkdir(parents=True, exist_ok=True)
        os.chmod(self._data_dir, 0o700)

    def _read_all(self) -> Dict[str, Any]:
        if not self._file_path.exists():
            return {"users": {}}
        raw = self._file_path.read_bytes()
        try:
            decrypted = self._fernet.decrypt(raw)
        except InvalidToken as exc:
            raise RuntimeError("Unable to decrypt stored credentials") from exc
        payload = json.loads(decrypted.decode("utf-8"))
        if not isinstance(payload, dict):
            return {"users": {}}
        payload.setdefault("users", {})
        return payload

    def _write_all(self, payload: Dict[str, Any]) -> None:
        self._ensure_dir()
        token = self._fernet.encrypt(json.dumps(payload).encode("utf-8"))
        tmp_path = self._file_path.with_suffix(".tmp")
        tmp_path.write_bytes(token)
        os.chmod(tmp_path, 0o600)
        tmp_path.replace(self._file_path)
        os.chmod(self._file_path, 0o600)

    @staticmethod
    def _mask(value: str) -> str:
        if len(value) <= 6:
            return "*" * len(value)
        return f"{value[:4]}...{value[-2:]}"

    def save_etoro_credentials(
        self,
        user_id: str,
        api_key: str,
        api_secret: str,
        base_url: str,
        environment: str,
    ) -> Dict[str, Any]:
        payload = {
            "api_key": api_key.strip(),
            "api_secret": api_secret.strip(),
            "base_url": validate_broker_base_url(base_url),
            "environment": environment.strip().lower(),
            "updated_at": datetime.now(timezone.utc).isoformat(),
        }
        with self._lock:
            stored = self._read_all()
            stored["users"][user_id] = payload
            self._write_all(stored)
        return {
            "configured": True,
            "api_key_masked": self._mask(payload["api_key"]),
            "base_url": payload["base_url"],
            "environment": payload["environment"],
            "updated_at": payload["updated_at"],
        }

    def get_etoro_credentials_status(self, user_id: str) -> Dict[str, Any]:
        with self._lock:
            stored = self._read_all()
        payload = stored.get("users", {}).get(user_id)
        if not payload:
            return {"configured": False}

        return {
            "configured": True,
            "api_key_masked": self._mask(payload.get("api_key", "")),
            "base_url": payload.get("base_url"),
            "environment": payload.get("environment"),
            "updated_at": payload.get("updated_at"),
        }

    def migrate_legacy_plaintext(self, owner_user_id: Optional[str]) -> None:
        """Move a legacy plaintext credentials file into encrypted storage."""
        if not LEGACY_CREDENTIALS_FILE.exists():
            return
        if not owner_user_id:
            raise RuntimeError(
                "A legacy credentials file is present. Set APP_USERNAME so it can be assigned to an owner."
            )

        with LEGACY_CREDENTIALS_FILE.open("r", encoding="utf-8") as handle:
            legacy = json.load(handle)

        api_key = str(legacy.get("api_key") or "").strip()
        api_secret = str(legacy.get("api_secret") or "").strip()
        base_url = str(legacy.get("base_url") or "https://api.etoro.com").strip()
        environment = str(legacy.get("environment") or "sandbox").strip()
        if api_key and api_secret:
            try:
                self.save_etoro_credentials(
                    owner_user_id, api_key, api_secret, base_url, environment
                )
            except ValueError:
                self.save_etoro_credentials(
                    owner_user_id,
                    api_key,
                    api_secret,
                    "https://api.etoro.com",
                    environment,
                )

        try:
            with LEGACY_CREDENTIALS_FILE.open("r+", encoding="utf-8") as handle:
                length = LEGACY_CREDENTIALS_FILE.stat().st_size
                handle.write("\0" * max(length, 1))
                handle.flush()
                os.fsync(handle.fileno())
        except OSError:
            logger.warning("Could not overwrite legacy credentials file before removal")
        LEGACY_CREDENTIALS_FILE.unlink(missing_ok=True)
        logger.info("Migrated legacy credentials file into encrypted storage")
