import pytest
from fastapi.testclient import TestClient

from backend.authentication.security import (
    generate_api_key,
    hash_api_key,
)
from backend.core.config import get_settings
from backend.main import app


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client


def test_api_key_generation():
    first = generate_api_key()
    second = generate_api_key()

    assert first.startswith("tmt_")
    assert first != second
    assert hash_api_key(first) == hash_api_key(first)
    assert hash_api_key(first) != first


def test_application(client):
    response = client.get("/")

    assert response.status_code == 200
    assert response.json()["name"] == "Tomato AI Platform"


def test_health(client):
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert "X-Request-ID" in response.headers


def test_readiness(client):
    response = client.get("/ready")

    assert response.status_code == 200
    assert response.json()["services"]["postgresql"]
    assert response.json()["services"]["redis"]


def test_unauthorized_access(client):
    response = client.get("/api/auth/me")

    assert response.status_code == 401


def test_invalid_login(client):
    response = client.post(
        "/api/auth/login",
        json={"password": "invalid-password"},
    )

    assert response.status_code == 401


def test_admin_login(client):
    password = get_settings().admin_password.get_secret_value()

    response = client.post(
        "/api/auth/login",
        json={"password": password},
    )

    assert response.status_code == 200

    token = response.json()["access_token"]

    profile = client.get(
        "/api/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert profile.status_code == 200
    assert profile.json()["role"] == "admin"


def test_validation_error(client):
    response = client.post(
        "/api/auth/login",
        json={},
    )

    assert response.status_code == 422
    assert "error" in response.json()


def test_invalid_token(client):
    response = client.get(
        "/api/auth/me",
        headers={"Authorization": "Bearer invalid-token"},
    )

    assert response.status_code == 401