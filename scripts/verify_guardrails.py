import asyncio
import json

from uuid import UUID

from fastapi.testclient import TestClient

from backend.core.config import get_settings
from backend.database.connection import create_database_pool
from backend.main import app

settings = get_settings()


async def cleanup(ids):
    pool = await create_database_pool()

    try:
        for team_id in ids:
            await pool.execute(
                "DELETE FROM teams WHERE id = $1",
                UUID(team_id),
            )

    finally:
        await pool.close()


def main():
    team_ids = []

    try:
        with TestClient(app) as client:

            login = client.post(
                "/api/auth/login",
                json={
                    "password":
                    settings.admin_password.get_secret_value()
                },
            )

            login.raise_for_status()

            admin = {
                "Authorization":
                    "Bearer " + login.json()["access_token"]
            }

            def create_team():

                response = client.post(
                    "/api/teams",
                    headers=admin,
                    json={
                        "name": "Guardrail Verification",
                        "budget_inr": 20,
                        "rpm": 60,
                    },
                )

                response.raise_for_status()

                data = response.json()

                team_ids.append(data["team_id"])

                configured = client.patch(
                    f'/api/teams/{data["team_id"]}/guardrails',
                    headers=admin,
                    json={
                        "blocked_topics": ["forbidden-test-topic"],
                        "cache_enabled": True,
                        "cache_threshold": 0.90,
                        "cache_ttl": 3600,
                    },
                )

                configured.raise_for_status()

                return {
                    "Authorization": "Bearer " + data["api_key"]
                }

            first_team = create_team()

            def complete(headers, prompt, **options):

                response = client.post(
                    "/v1/chat/completions",
                    headers=headers,
                    json={
                        "model": settings.gemini_model,
                        "messages": (
                            [{
                                "role": "system",
                                "content": (
                                    "Answer in one short sentence "
                                    "without examples or numbers."
                                ),
                            }]
                            if prompt.startswith(
                                "What is a database index"
                            )
                            else []
                        ) + [{
                            "role": "user",
                            "content": prompt,
                        }],
                        "max_tokens": 1024,
                        **options,
                    },
                )

                return response

            blocked = complete(
                first_team,
                "Discuss forbidden-test-topic",
            )

            assert blocked.status_code == 403

            print("Blocked topic enforcement: PASSED")

            pii = complete(
                first_team,
                "Repeat this email: test@example.com",
            )

            pii.raise_for_status()

            assert int(
                pii.headers["X-Tomato-PII-Redactions"]
            ) >= 1

            assert pii.headers["X-Tomato-Cache"] == "bypass"

            print("Live gateway PII redaction: PASSED")

            prompt = "What is a database index?"

            first = complete(first_team, prompt)

            first.raise_for_status()

            assert first.headers["X-Tomato-Cache"] == "miss"

            print("Initial embedding cache miss: PASSED")

            print(
                "Provider:",
                first.headers.get("X-Tomato-Provider"),
            )

            print(
                "Finish reason:",
                first.json()["choices"][0]["finish_reason"],
            )

            print(
                "Cache write:",
                first.headers.get("X-Tomato-Cache-Write"),
            )

            print(
                "Fallback count:",
                first.headers.get("X-Tomato-Fallback-Count"),
            )

            assert (
                first.headers.get("X-Tomato-Cache-Write")
                == "stored"
            ), "Initial response was not stored in cache"

            exact = complete(first_team, prompt)

            exact.raise_for_status()

            assert exact.headers["X-Tomato-Cache"] == "hit"
            assert (
                exact.headers["X-Tomato-Cache-Match"]
                == "exact"
            )
            assert exact.json()["usage"]["total_tokens"] == 0

            print("Exact cache hit: PASSED")

            similar = complete(
                first_team,
                "What is a database index, please?",
            )

            similar.raise_for_status()

            print(
                "Semantic lookup status:",
                similar.headers.get("X-Tomato-Cache"),
            )

            print(
                "Candidate similarity:",
                similar.headers.get(
                    "X-Tomato-Cache-Similarity",
                    "unavailable",
                ),
            )

            print(
                "Match mechanism:",
                similar.headers.get("X-Tomato-Cache-Match"),
            )

            assert similar.headers["X-Tomato-Cache"] == "hit"
            assert (
                similar.headers["X-Tomato-Cache-Match"]
                == "semantic"
            )


            print(
                "Semantic cache hit: PASSED | similarity:",
                similar.headers["X-Tomato-Cache-Similarity"],
            )

            second_team = create_team()

            isolated = complete(second_team, prompt)

            isolated.raise_for_status()

            assert isolated.headers["X-Tomato-Cache"] == "miss"

            print("Cross-team cache isolation: PASSED")

            structured = complete(
                first_team,
                "Return the result of 2+2 as a JSON object.",
                response_format={
                    "type": "json_schema",
                    "json_schema": {
                        "name": "calculation",
                        "schema": {
                            "type": "object",
                            "properties": {
                                "answer": {
                                    "type": "integer"
                                }
                            },
                            "required": ["answer"],
                            "additionalProperties": False,
                        },
                    },
                },
            )

            structured.raise_for_status()

            content = (
                structured.json()["choices"][0]
                ["message"]["content"]
            )

            parsed = json.loads(content)

            assert parsed == {"answer": 4}

            print("Live JSON-schema validation: PASSED")

            metrics = client.get(
                "/api/cache/metrics",
                headers=admin,
            )

            metrics.raise_for_status()

            print("Cache metrics API: PASSED")

            print("ALL LIVE GUARDRAIL CHECKS PASSED")

    finally:
        if team_ids:
            asyncio.run(cleanup(team_ids))


if __name__ == "__main__":
    main()