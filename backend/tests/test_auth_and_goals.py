import os
import stat
import subprocess
import sys
from pathlib import Path

from tests.conftest import (
    TEST_PASSWORD,
    TEST_PASSWORD_B,
    TEST_USERNAME,
    TEST_USERNAME_B,
    auth_header,
    login,
)


PROTECTED_ROUTES = [
    ("GET", "/"),
    ("GET", "/api/signals"),
    ("GET", "/api/signals/example"),
    ("POST", "/api/signals/example/approve"),
    ("POST", "/api/signals/example/reject"),
    ("GET", "/api/positions"),
    ("GET", "/api/positions/example"),
    ("GET", "/api/markets"),
    ("GET", "/api/markets/BTC"),
    ("GET", "/api/performance"),
    ("GET", "/api/performance/trades"),
    ("GET", "/api/advice"),
    ("GET", "/api/strategy/goals"),
    ("POST", "/api/strategy/goals"),
    ("GET", "/api/strategy/goals/example"),
    ("PUT", "/api/strategy/goals/example"),
    ("DELETE", "/api/strategy/goals/example"),
    ("GET", "/api/strategy/goals/example/progress"),
    ("GET", "/api/strategy/goals/example/recommendations"),
    ("POST", "/api/strategy/build"),
    ("GET", "/api/strategy/active"),
    ("PUT", "/api/strategy/active"),
    ("GET", "/api/settings/etoro-credentials"),
    ("POST", "/api/settings/etoro-credentials"),
    ("GET", "/api/bot/status"),
    ("POST", "/api/bot/run"),
    ("GET", "/api/bot/recommendations"),
    ("POST", "/api/bot/config"),
    ("GET", "/api/bot/learning-report"),
    ("GET", "/api/auth/me"),
]


def test_health_check_stays_open(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "healthy"}


def test_unauthenticated_api_routes_are_rejected(client):
    for method, path in PROTECTED_ROUTES:
        response = client.request(method, path, json={})
        assert response.status_code == 401, f"{method} {path} returned {response.status_code}"


def test_login_and_authenticated_reads_succeed(client):
    token = login(client, TEST_USERNAME, TEST_PASSWORD)
    headers = auth_header(token)

    me = client.get("/api/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["username"] == TEST_USERNAME

    for path in [
        "/api/performance",
        "/api/positions",
        "/api/signals",
        "/api/markets",
        "/api/bot/status",
        "/api/settings/etoro-credentials",
        "/api/strategy/goals",
    ]:
        response = client.get(path, headers=headers)
        assert response.status_code == 200, path


def test_goal_ids_are_not_sequential(client):
    token = login(client, TEST_USERNAME, TEST_PASSWORD)
    headers = auth_header(token)
    payload = {
        "initial_investment": 500,
        "target_amount": 800,
        "timeframe_days": 20,
        "risk_tolerance": "moderate",
    }
    first = client.post("/api/strategy/goals", headers=headers, json=payload)
    second = client.post("/api/strategy/goals", headers=headers, json=payload)
    assert first.status_code == 200
    assert second.status_code == 200
    first_id = first.json()["id"]
    second_id = second.json()["id"]
    assert first_id != "goal_1"
    assert second_id != "goal_2"
    assert first_id != second_id
    assert len(first_id) >= 32


def test_user_cannot_access_another_users_goal(client):
    token_a = login(client, TEST_USERNAME, TEST_PASSWORD)
    token_b = login(client, TEST_USERNAME_B, TEST_PASSWORD_B)
    headers_a = auth_header(token_a)
    headers_b = auth_header(token_b)

    created = client.post(
        "/api/strategy/goals",
        headers=headers_a,
        json={
            "initial_investment": 500,
            "target_amount": 900,
            "timeframe_days": 15,
            "risk_tolerance": "low",
        },
    )
    assert created.status_code == 200
    goal_id = created.json()["id"]

    listed_b = client.get("/api/strategy/goals", headers=headers_b)
    assert listed_b.status_code == 200
    assert listed_b.json() == []

    assert client.get(f"/api/strategy/goals/{goal_id}", headers=headers_b).status_code == 404
    assert (
        client.put(
            f"/api/strategy/goals/{goal_id}",
            headers=headers_b,
            json={"target_amount": 1200},
        ).status_code
        == 404
    )
    assert client.delete(f"/api/strategy/goals/{goal_id}", headers=headers_b).status_code == 404
    assert client.get(f"/api/strategy/goals/{goal_id}/progress", headers=headers_b).status_code == 404
    assert (
        client.get(f"/api/strategy/goals/{goal_id}/recommendations", headers=headers_b).status_code
        == 404
    )

    owned = client.get(f"/api/strategy/goals/{goal_id}", headers=headers_a)
    assert owned.status_code == 200
    updated = client.put(
        f"/api/strategy/goals/{goal_id}",
        headers=headers_a,
        json={"target_amount": 950},
    )
    assert updated.status_code == 200
    assert updated.json()["target_amount"] == 950
    deleted = client.delete(f"/api/strategy/goals/{goal_id}", headers=headers_a)
    assert deleted.status_code == 200


def test_credentials_are_encrypted_and_restricted(client):
    token = login(client, TEST_USERNAME, TEST_PASSWORD)
    headers = auth_header(token)

    rejected = client.post(
        "/api/settings/etoro-credentials",
        headers=headers,
        json={
            "api_key": "fake-api-key-123",
            "api_secret": "fake-api-secret-123",
            "base_url": "https://example.com",
            "environment": "sandbox",
        },
    )
    assert rejected.status_code == 400

    saved = client.post(
        "/api/settings/etoro-credentials",
        headers=headers,
        json={
            "api_key": "fake-api-key-123",
            "api_secret": "fake-api-secret-123",
            "base_url": "https://api.etoro.com",
            "environment": "sandbox",
        },
    )
    assert saved.status_code == 200
    body = saved.json()
    assert body["configured"] is True
    assert "fake-api-secret-123" not in str(body)
    assert body["api_key_masked"].startswith("fake")

    data_dir = Path(os.environ["DATA_DIR"])
    cred_path = data_dir / "credentials.enc"
    assert cred_path.exists()
    raw = cred_path.read_bytes()
    assert b"fake-api-key-123" not in raw
    assert b"fake-api-secret-123" not in raw
    mode = stat.S_IMODE(cred_path.stat().st_mode)
    assert mode == 0o600
    dir_mode = stat.S_IMODE(data_dir.stat().st_mode)
    assert dir_mode == 0o700


def test_runtime_data_path_is_gitignored():
    repo_root = Path(__file__).resolve().parents[2]
    result = subprocess.run(
        ["git", "check-ignore", "-q", "backend/data/etoro_credentials.json"],
        cwd=repo_root,
        check=False,
    )
    assert result.returncode == 0


def test_startup_fails_without_required_secrets():
    env = os.environ.copy()
    env["AUTH_SECRET"] = ""
    env["CREDENTIALS_ENCRYPTION_KEY"] = ""
    env["DATA_DIR"] = "/tmp/tradingapp-ri-missing-secrets"
    backend_dir = Path(__file__).resolve().parents[1]
    result = subprocess.run(
        [sys.executable, "-c", "from app.main import app"],
        cwd=backend_dir,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode != 0
