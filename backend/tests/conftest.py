import os
import shutil
from pathlib import Path

import pytest
from cryptography.fernet import Fernet


TEST_DATA_DIR = Path("/tmp/tradingapp-ri-tests")
TEST_AUTH_SECRET = "test-auth-secret-value-32chars-min"
TEST_FERNET_KEY = Fernet.generate_key().decode("utf-8")
TEST_USERNAME = "alice"
TEST_PASSWORD = "alice-password-not-real"
TEST_USERNAME_B = "bob"
TEST_PASSWORD_B = "bob-password-not-real"


def pytest_configure() -> None:
    if TEST_DATA_DIR.exists():
        shutil.rmtree(TEST_DATA_DIR)
    TEST_DATA_DIR.mkdir(parents=True, exist_ok=True)
    os.chmod(TEST_DATA_DIR, 0o700)
    os.environ["AUTH_SECRET"] = TEST_AUTH_SECRET
    os.environ["CREDENTIALS_ENCRYPTION_KEY"] = TEST_FERNET_KEY
    os.environ["DATA_DIR"] = str(TEST_DATA_DIR)
    os.environ["APP_USERNAME"] = TEST_USERNAME
    os.environ["APP_PASSWORD"] = TEST_PASSWORD
    os.environ["HOST"] = "127.0.0.1"


@pytest.fixture(autouse=True)
def reset_runtime_state():
    from app.services.strategy_builder import strategy_builder
    from app.services.user_store import user_store

    strategy_builder.reset()
    user_store.ensure_bootstrap_user()
    if not user_store.get_by_username(TEST_USERNAME_B):
        user_store.create_user(TEST_USERNAME_B, TEST_PASSWORD_B)
    yield
    strategy_builder.reset()


@pytest.fixture
def client():
    from fastapi.testclient import TestClient
    from app.main import app

    with TestClient(app) as test_client:
        yield test_client


def login(client, username: str, password: str) -> str:
    response = client.post("/api/auth/login", json={"username": username, "password": password})
    assert response.status_code == 200, response.text
    return response.json()["token"]


def auth_header(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}
