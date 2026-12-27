import pytest

from unittest.mock import AsyncMock
from uuid import uuid4

from backend.cache.service import CacheLookup, store


def cache_lookup():
    return CacheLookup(
        context_hash="test-context",
        request_hash="test-request",
        prompt="What is a database index?",
        embedding="[" + ",".join(["0.1"] * 768) + "]",
        status="miss",
    )


def response(content, reason="stop"):

    return {
        "choices": [{
            "finish_reason": reason,
            "message": {
                "role": "assistant",
                "content": content,
            },
        }],
    }


@pytest.mark.asyncio
async def test_complete_answer_is_cached():

    db = AsyncMock()

    status = await store(
        db,
        {"id": uuid4(), "cache_ttl": 3600},
        cache_lookup(),
        response("An index improves database queries."),
        "test-model",
    )

    assert status == "stored"
    db.execute.assert_awaited_once()


@pytest.mark.asyncio
async def test_truncated_answer_is_not_cached():

    db = AsyncMock()

    status = await store(
        db,
        {"id": uuid4(), "cache_ttl": 3600},
        cache_lookup(),
        response("Incomplete answer", "length"),
        "test-model",
    )

    assert status == "skipped_incomplete_response"
    db.execute.assert_not_awaited()


@pytest.mark.asyncio
async def test_sensitive_answer_is_not_cached():

    db = AsyncMock()

    status = await store(
        db,
        {"id": uuid4(), "cache_ttl": 3600},
        cache_lookup(),
        response("Contact test@example.com"),
        "test-model",
    )

    assert status == "skipped_sensitive_content"
    db.execute.assert_not_awaited()
