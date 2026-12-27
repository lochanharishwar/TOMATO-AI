import asyncio
import json

from fastapi.testclient import TestClient

from backend.authentication.security import hash_api_key
from backend.core.config import get_settings
from backend.database.connection import create_database_pool
from backend.main import app

settings = get_settings()


async def verify_record(key, reported_usage):
    pool = await create_database_pool()

    try:
        row = await pool.fetchrow(
            """
            SELECT t.tokens_used,
                   t.spent_inr,
                   t.reserved_tokens,
                   t.reserved_inr,
                   l.total_tokens,
                   l.status
            FROM teams t
            JOIN api_keys k ON k.team_id = t.id
            JOIN usage_ledger l ON l.team_id = t.id
            WHERE k.key_hash = $1
              AND l.status = 'accounted'
            ORDER BY l.created_at DESC
            LIMIT 1
            """,
            hash_api_key(key),
        )

        assert row is not None
        assert row["tokens_used"] == reported_usage["total_tokens"]
        assert row["total_tokens"] == reported_usage["total_tokens"]
        assert row["spent_inr"] > 0
        assert row["reserved_tokens"] == 0
        assert row["reserved_inr"] == 0

        print(
            "Persisted usage:",
            row["total_tokens"],
            "tokens | INR",
            row["spent_inr"],
        )

    finally:
        await pool.close()


async def cleanup(keys):
    pool = await create_database_pool()

    try:
        for key in keys:
            await pool.execute(
                """
                DELETE FROM teams
                WHERE id IN (
                    SELECT team_id FROM api_keys
                    WHERE key_hash = $1
                )
                """,
                hash_api_key(key),
            )

    finally:
        await pool.close()


def main():
    keys = []

    body = {
        "model": settings.groq_model,
        "messages": [
            {
                "role": "user",
                "content": "Reply TOMATO.",
            }
        ],
        "max_tokens": 256,
    }

    try:
        with TestClient(app) as client:

            def create_team(**options):
                response = client.post(
                    "/api/eval/team",
                    json={
                        "name": "Budget Verification",
                        **options,
                    },
                )

                response.raise_for_status()

                key = response.json()["api_key"]

                keys.append(key)

                return key

            def auth(key):
                return {
                    "Authorization": f"Bearer {key}"
                }

            # 1. Zero INR budget must reject before calling an LLM.

            zero_budget = create_team(
                budget_inr=0,
                rpm=60,
            )

            result = client.post(
                "/v1/chat/completions",
                headers=auth(zero_budget),
                json=body,
            )

            assert result.status_code == 429

            print("Zero INR budget: PASSED")

            # 2. Zero token budget must also reject.

            zero_tokens = create_team(
                budget_inr=100,
                token_budget=0,
                rpm=60,
            )

            result = client.post(
                "/v1/chat/completions",
                headers=auth(zero_tokens),
                json=body,
            )

            assert result.status_code == 429

            print("Zero token budget: PASSED")

            # 3. Successful request with actual provider usage.

            rate_key = create_team(
                budget_inr=10,
                rpm=1,
            )

            first = client.post(
                "/v1/chat/completions",
                headers=auth(rate_key),
                json=body,
            )

            first.raise_for_status()

            usage = first.json()["usage"]

            assert first.headers["X-Tomato-Accounting"] == "accounted"

            assert int(
                first.headers["X-Tomato-Total-Tokens"]
            ) == usage["total_tokens"]

            asyncio.run(
                verify_record(rate_key, usage)
            )

            print("Non-stream token accounting: PASSED")

            # 4. The second request under a 1 RPM key must fail.

            second = client.post(
                "/v1/chat/completions",
                headers=auth(rate_key),
                json=body,
            )

            assert second.status_code == 429
            assert "Retry-After" in second.headers

            print("Rolling per-key RPM enforcement: PASSED")

            # 5. A streamed response must also be accounted for.

            stream_key = create_team(
                budget_inr=10,
                rpm=60,
            )

            stream_usage = None
            finished = False

            with client.stream(
                "POST",
                "/v1/chat/completions",
                headers=auth(stream_key),
                json={
                    **body,
                    "model": settings.gemini_model,
                    "stream": True,
                    "stream_options": {
                        "include_usage": True
                    },
                },
            ) as response:

                response.raise_for_status()

                for line in response.iter_lines():

                    if line == "data: [DONE]":
                        finished = True
                        continue

                    if not line.startswith("data: {"):
                        continue

                    chunk = json.loads(line[6:])

                    if chunk.get("error"):
                        raise RuntimeError(
                            "Streaming verification failed"
                        )

                    if chunk.get("usage"):
                        stream_usage = chunk["usage"]

            assert finished
            assert stream_usage is not None

            asyncio.run(
                verify_record(
                    stream_key,
                    stream_usage,
                )
            )

            print("Streaming token accounting: PASSED")

            print("ALL LIVE BUDGET CHECKS PASSED")

    finally:
        if keys:
            asyncio.run(cleanup(keys))


if __name__ == "__main__":
    main()