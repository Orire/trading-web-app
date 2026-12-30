"""
Local user account storage.
"""

from __future__ import annotations

from pathlib import Path
from threading import Lock
from typing import Any, Dict, List, Optional
import json
import os
import uuid

from app.auth import AuthenticatedUser, hash_password, verify_password
from app.settings import get_settings


class UserStore:
    def __init__(self, data_dir: Optional[Path] = None) -> None:
        self._lock = Lock()
        settings = get_settings()
        self._data_dir = Path(data_dir) if data_dir else settings.resolved_data_dir()
        self._file_path = self._data_dir / "users.json"

    def _ensure_dir(self) -> None:
        self._data_dir.mkdir(parents=True, exist_ok=True)
        os.chmod(self._data_dir, 0o700)

    def _read(self) -> Dict[str, Any]:
        if not self._file_path.exists():
            return {"users": []}
        with self._file_path.open("r", encoding="utf-8") as handle:
            payload = json.load(handle)
        if not isinstance(payload, dict) or "users" not in payload:
            return {"users": []}
        return payload

    def _write(self, payload: Dict[str, Any]) -> None:
        self._ensure_dir()
        tmp_path = self._file_path.with_suffix(".tmp")
        with tmp_path.open("w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2)
        os.chmod(tmp_path, 0o600)
        tmp_path.replace(self._file_path)
        os.chmod(self._file_path, 0o600)

    def list_users(self) -> List[Dict[str, Any]]:
        with self._lock:
            return list(self._read().get("users", []))

    def get_by_username(self, username: str) -> Optional[Dict[str, Any]]:
        needle = username.strip().lower()
        for user in self.list_users():
            if str(user.get("username", "")).lower() == needle:
                return user
        return None

    def get_by_id(self, user_id: str) -> Optional[Dict[str, Any]]:
        for user in self.list_users():
            if user.get("id") == user_id:
                return user
        return None

    def create_user(self, username: str, password: str) -> AuthenticatedUser:
        cleaned = username.strip()
        if not cleaned or not password:
            raise ValueError("Username and password are required")
        with self._lock:
            payload = self._read()
            users = payload.setdefault("users", [])
            for user in users:
                if str(user.get("username", "")).lower() == cleaned.lower():
                    raise ValueError("Username already exists")
            record = {
                "id": uuid.uuid4().hex,
                "username": cleaned,
                "password_hash": hash_password(password),
            }
            users.append(record)
            self._write(payload)
        return AuthenticatedUser(id=record["id"], username=record["username"])

    def upsert_user(self, username: str, password: str) -> AuthenticatedUser:
        existing = self.get_by_username(username)
        if not existing:
            return self.create_user(username, password)
        with self._lock:
            payload = self._read()
            for user in payload.get("users", []):
                if user.get("id") == existing["id"]:
                    user["password_hash"] = hash_password(password)
                    user["username"] = username.strip()
                    self._write(payload)
                    return AuthenticatedUser(id=user["id"], username=user["username"])
        return AuthenticatedUser(id=existing["id"], username=existing["username"])

    def authenticate(self, username: str, password: str) -> Optional[AuthenticatedUser]:
        user = self.get_by_username(username)
        if not user:
            return None
        if not verify_password(password, str(user.get("password_hash", ""))):
            return None
        return AuthenticatedUser(id=str(user["id"]), username=str(user["username"]))

    def ensure_bootstrap_user(self) -> None:
        settings = get_settings()
        username = settings.app_username.strip()
        password = settings.app_password
        users = self.list_users()
        if username and password:
            self.upsert_user(username, password)
            return
        if not users:
            raise RuntimeError(
                "No user accounts are configured. Set APP_USERNAME and APP_PASSWORD."
            )


user_store = UserStore()
