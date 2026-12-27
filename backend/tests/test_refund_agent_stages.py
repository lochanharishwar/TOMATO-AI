import json

from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import pytest

from backend.agents import refund_agent as agent
from backend.agents.refund_tools import TOOLS


DEFINITIONS = {
    tool["function"]["name"]: tool
    for tool in TOOLS
}


def test_confirmation_gate():

    eligible = {"eligible": True}

    assert agent.should_issue_refund(True, eligible)

    assert not agent.should_issue_refund(False, eligible)

    assert not agent.should_issue_refund(
        True,
        {"eligible": False},
    )


def test_tool_scope_and_schema():

    message = {
        "tool_calls": [{
            "function": {
                "name": "get_order",
                "arguments": json.dumps({
                    "order_id": "ORD-1002",
                }),
            },
        }],
    }

    assert agent.parse_tool_arguments(
        message,
        DEFINITIONS["get_order"],
        "ORD-1001",
    ) is None

    message["tool_calls"][0]["function"]["arguments"] = (
        json.dumps({"order_id": "ORD-1001"})
    )

    assert agent.parse_tool_arguments(
        message,
        DEFINITIONS["get_order"],
        "ORD-1001",
    ) == {"order_id": "ORD-1001"}


def test_provider_independent_messages():

    messages = agent.build_stage_messages(
        "check_refund_eligibility",
        "ORD-1001",
        False,
        [
            {"role": "user", "content": "Check refund"},
            {
                "role": "tool",
                "tool_call_id": "foreign-provider-id",
                "content": "{}",
            },
        ],
        [{
            "name": "get_order",
            "result": {"success": True},
        }],
    )

    assert [
        message["role"] for message in messages
    ] == ["system", "user"]

    assert "foreign-provider-id" not in json.dumps(messages)


@pytest.mark.asyncio
async def test_cross_provider_tool_recovery(monkeypatch):

    requests = []

    class FakeClient:

        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            pass

        async def post(self, path, headers, json):

            requests.append(json)

            name = json["tools"][0]["function"]["name"]

            assert path == "/v1/chat/completions"

            assert [
                item["role"]
                for item in json["messages"]
            ] == ["system", "user"]

            if len(requests) == 2:

                return httpx.Response(
                    400,
                    headers={"X-Request-ID": "req-rejected"},
                )

            arguments = {
                "order_id": "ORD-1001",
            }

            if name == "issue_refund":
                arguments["reason"] = "Customer confirmed"

            import json as encoder

            return httpx.Response(
                200,
                headers={
                    "X-Tomato-Provider": (
                        "groq" if len(requests) == 1 else "gemini"
                    ),
                    "X-Request-ID": f"req-{len(requests)}",
                },
                json={
                    "choices": [{
                        "message": {
                            "tool_calls": [{
                                "function": {
                                    "name": name,
                                    "arguments": encoder.dumps(
                                        arguments
                                    ),
                                },
                            }],
                        },
                    }],
                },
            )

    monkeypatch.setattr(
        agent.httpx,
        "AsyncClient",
        FakeClient,
    )

    monkeypatch.setattr(
        agent,
        "get_settings",
        lambda: SimpleNamespace(
            gemini_model="gemini-test",
            groq_model="groq-test",
        ),
    )

    tool = AsyncMock(side_effect=[
        {"success": True, "order": {"id": "ORD-1001"}},
        {"eligible": True, "amount_inr": 100},
        {
            "success": True,
            "refund": {"amount_inr": 100},
        },
    ])

    monkeypatch.setattr(agent, "execute_tool", tool)

    db = AsyncMock()
    db.fetchval.return_value = "test-key-id"

    result = await agent.run_agent(
        SimpleNamespace(
            state=SimpleNamespace(db=db),
        ),
        "test-team",
        "ORD-1001",
        [{"role": "user", "content": "Confirm mock refund"}],
        model="groq-test",
        confirmed=True,
    )

    assert result["error"] is None

    assert result["refund"]["amount_inr"] == 100

    assert result["providers"] == ["groq", "gemini"]

    assert len(requests) == 4

    assert tool.await_count == 3

    assert requests[2]["model"] == "gemini-test"

    assert requests[2]["tool_choice"] == "auto"