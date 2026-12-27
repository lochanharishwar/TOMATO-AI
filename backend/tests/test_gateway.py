import asyncio
import uuid

import pytest

from fastapi.testclient import TestClient

from backend.main import app
from backend.database.redis_client import create_redis_client
from backend.routing.circuit_breaker import CircuitBreaker


def test_gateway_requires_key():
    with TestClient(app) as client:
        response = client.post(
            "/v1/chat/completions",
            json={
                "model": "auto",
                "messages": [
                    {"role": "user", "content": "Hello"}
                ],
            },
        )

        assert response.status_code == 401


def test_gateway_rejects_invalid_key():
    with TestClient(app) as client:
        response = client.post(
            "/v1/chat/completions",
            headers={"Authorization": "Bearer tmt_invalid"},
            json={
                "model": "auto",
                "messages": [
                    {"role": "user", "content": "Hello"}
                ],
            },
        )

        assert response.status_code == 401


def test_required_provider_endpoint():
    with TestClient(app) as client:
        response = client.get("/api/eval/providers")

        assert response.status_code == 200
        assert set(response.json()["providers"]) == {
            "gemini", "groq"
        }


@pytest.mark.asyncio
async def test_circuit_breaker():
    redis = await create_redis_client()

    breaker = CircuitBreaker(
        redis,
        "test-" + uuid.uuid4().hex,
        threshold=2,
        cooldown=1,
    )

    try:
        first = await breaker.acquire()
        assert first >= 0
        await breaker.report(first, False)

        second = await breaker.acquire()
        assert second >= 0
        await breaker.report(second, False)

        assert (await breaker.status())["state"] == "open"
        assert await breaker.acquire() == -1

        await asyncio.sleep(1.1)

        probe = await breaker.acquire()

        assert probe >= 0
        assert (await breaker.status())["state"] == "half_open"
        assert await breaker.acquire() == -1

        await breaker.report(probe, True)

        assert (await breaker.status())["state"] == "closed"

    finally:
        await redis.delete(breaker.key)
        await redis.aclose()