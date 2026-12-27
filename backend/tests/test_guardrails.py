from decimal import Decimal
from types import SimpleNamespace

import pytest

from fastapi import HTTPException

from backend.guardrails.policy import (
    redact_text,
    sanitize,
    check_blocked_topics,
)

from backend.guardrails.structured import (
    build_validator,
    complete_structured,
    validate_output,
)

from backend.cache.service import safe_similarity


@pytest.mark.parametrize(
    "data,expected",
    [
        ("Call 9876543210", "[PHONE_REDACTED]"),
        ("Email user@example.com", "[EMAIL_REDACTED]"),
        ("ID 1234 5678 9012", "[AADHAAR_REDACTED]"),
        ("PAN ABCDE1234F", "[PAN_REDACTED]"),
    ],
)
def test_pii_redaction(data, expected):

    result, count = redact_text(data)

    assert expected in result
    assert count == 1


def test_nested_redaction():

    data, count = sanitize({
        "arguments": '{"email":"user@example.com"}'
    })

    assert "user@example.com" not in data["arguments"]
    assert count == 1


def test_blocked_topics():

    with pytest.raises(HTTPException) as error:
        check_blocked_topics(
            [{"role": "user", "content": "Discuss forbidden-topic"}],
            ["forbidden-topic"],
        )

    assert error.value.status_code == 403


def validator():
    return build_validator({
        "type": "json_schema",
        "json_schema": {
            "name": "answer",
            "schema": {
                "type": "object",
                "properties": {
                    "answer": {"type": "integer"}
                },
                "required": ["answer"],
            },
        },
    })


def test_json_schema():
    schema = validator()

    assert validate_output('{"answer":4}', schema)
    assert not validate_output('{"answer":"four"}', schema)
    assert not validate_output("not-json", schema)


def test_semantic_cache_matching():

    assert safe_similarity(
        "What is a database index?",
        "What is a database index, please?",
    )

    assert not safe_similarity(
        "What is the capital of France?",
        "What is the capital of Germany?",
    )

    assert not safe_similarity(
        "Is a refund allowed?",
        "Is a refund not allowed?",
    )


@pytest.mark.asyncio
async def test_one_repair(monkeypatch):

    calls = []

    async def fake_execute(**kwargs):
        calls.append(kwargs)

        content = (
            '{"answer":"four"}'
            if len(calls) == 1
            else '{"answer":4}'
        )

        return SimpleNamespace(
            provider="test",
            model="test-model",

            response={
                "choices": [{
                    "message": {"content": content}
                }],
                "usage": {
                    "prompt_tokens": 10,
                    "completion_tokens": 5,
                    "total_tokens": 15,
                },
            },

            accounting={
                "status": "accounted",
                "total_tokens": 15,
                "cost_inr": Decimal("0.01"),
            },
        )

    monkeypatch.setattr(
        "backend.guardrails.structured.execute",
        fake_execute,
    )

    result, repaired = await complete_structured(
        request=None,
        team={},
        model="auto",
        messages=[{
            "role": "user",
            "content": "Calculate 2+2",
        }],
        options={},
        validator=validator(),
    )

    assert repaired is True
    assert len(calls) == 2
    assert result.response["usage"]["total_tokens"] == 30
    assert result.accounting["cost_inr"] == Decimal("0.02")