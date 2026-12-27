import asyncio

from fastapi.testclient import TestClient

from backend.authentication.security import hash_api_key
from backend.core.config import get_settings
from backend.database.connection import create_database_pool
from backend.main import app

settings = get_settings()


async def cleanup(key):
    pool = await create_database_pool()

    try:
        await pool.execute(
            """
            DELETE FROM teams
            WHERE id IN (
                SELECT team_id FROM api_keys WHERE key_hash = $1
            )
            """,
            hash_api_key(key),
        )
    finally:
        await pool.close()


def check(response, expected_provider):
    if response.status_code != 200:
        raise RuntimeError(
            f"HTTP {response.status_code}: gateway request failed"
        )

    actual = response.headers.get("X-Tomato-Provider")

    if actual != expected_provider:
        raise RuntimeError(
            f"Expected {expected_provider}, received {actual}"
        )


def main():
    key = None

    try:
        with TestClient(app) as client:

            providers = client.get("/api/eval/providers")
            providers.raise_for_status()

            print("Test hook providers:", providers.json())

            team = client.post(
                "/api/eval/team",
                json={
                    "name": "Gateway Verification",
                    "rpm": 60,
                    "budget_inr": 10,
                    "blocked_topics": [],
                },
            )

            team.raise_for_status()

            key = team.json()["api_key"]

            print("Team creation: PASSED")
            print("API key creation: PASSED")

            headers = {"Authorization": f"Bearer {key}"}

            body = {
                "messages": [
                    {
                        "role": "user",
                        "content": "Reply with the word TOMATO."
                    }
                ],
                "max_tokens": 256,
            }

            response = client.post(
                "/v1/chat/completions",
                headers=headers,
                json={**body, "model": settings.gemini_model},
            )

            check(response, "gemini")

            assert response.json().get("usage")

            print("Gemini through gateway: PASSED")

            response = client.post(
                "/v1/chat/completions",
                headers=headers,
                json={**body, "model": settings.groq_model},
            )

            check(response, "groq")

            assert response.json().get("usage")

            print("Groq through gateway: PASSED")

            response = client.post(
                "/v1/chat/completions",
                headers={
                    **headers,
                    "X-Tomato-Chaos": "fail-provider=gemini",
                },
                json={**body, "model": settings.gemini_model},
            )

            check(response, "groq")

            assert int(response.headers["X-Tomato-Fallback-Count"]) >= 1

            print("Gemini failure -> Groq fallback: PASSED")

            with client.stream(
                "POST",
                "/v1/chat/completions",
                headers={
                    **headers,
                    "X-Tomato-Chaos": "fail-provider=groq",
                },
                json={
                    **body,
                    "model": settings.groq_model,
                    "stream": True,
                    "stream_options": {"include_usage": True},
                },
            ) as response:

                check(response, "gemini")

                lines = list(response.iter_lines())

                assert any(
                    line.startswith("data: {") for line in lines
                )

                assert "data: [DONE]" in lines
                assert not any('"stream_error"' in line for line in lines)

            print("Groq failure -> Gemini streaming fallback: PASSED")

            tools = [{
                "type": "function",
                "function": {
                    "name": "get_order",
                    "description": "Retrieve order information",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "order_id": {"type": "string"}
                        },
                        "required": ["order_id"],
                    },
                },
            }]

            for model, provider in [
                (settings.gemini_model, "gemini"),
                (settings.groq_model, "groq"),
            ]:

                response = client.post(
                    "/v1/chat/completions",
                    headers=headers,
                    json={
                        "model": model,
                        "messages": [{
                            "role": "user",
                            "content": (
                                "Call get_order for ORD-1001. "
                                "Do not answer directly."
                            ),
                        }],
                        "tools": tools,
                        "tool_choice": "auto",
                        "max_tokens": 256,
                    },
                )

                check(response, provider)

                calls = response.json()["choices"][0]["message"].get(
                    "tool_calls", []
                )

                assert any(
                    call.get("function", {}).get("name") == "get_order"
                    for call in calls
                )

                print(f"{provider} gateway tool calling: PASSED")

            print("ALL LIVE GATEWAY CHECKS PASSED")

    finally:
        if key:
            asyncio.run(cleanup(key))


if __name__ == "__main__":
    main()