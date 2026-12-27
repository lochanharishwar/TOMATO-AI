import asyncio
import json
import time

from uuid import UUID

from fastapi.testclient import TestClient

from backend.core.config import get_settings
from backend.database.connection import create_database_pool
from backend.main import app

settings = get_settings()


async def cleanup(team_id):

    pool = await create_database_pool()

    try:

        await pool.execute(
            "DELETE FROM teams WHERE id=$1",
            UUID(team_id),
        )

    finally:

        await pool.close()


def main():

    team_id = None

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

            created = client.post(
                "/api/teams",
                headers=admin,
                json={
                    "name":"Trace Verification",
                    "budget_inr":25,
                    "rpm":60,
                },
            )

            created.raise_for_status()

            team = created.json()

            team_id = team["team_id"]

            headers = {
                "Authorization":
                "Bearer " + team["api_key"],
                "X-Tomato-Cache":"bypass",
            }

            body = {
                "model":settings.groq_model,
                "messages":[{
                    "role":"user",
                    "content":"Reply with TOMATO only.",
                }],
                "max_tokens":512,
            }

            normal = client.post(
                "/v1/chat/completions",
                headers=headers,
                json=body,
            )

            normal.raise_for_status()

            print("Normal gateway request: PASSED")

            fallback = client.post(
                "/v1/chat/completions",
                headers={
                    **headers,
                    "X-Tomato-Chaos":"fail-provider=groq",
                },
                json=body,
            )

            fallback.raise_for_status()

            assert (
                fallback.headers["X-Tomato-Provider"]
                == "gemini"
            )

            print("Fallback gateway request: PASSED")

            with client.stream(
                "POST",
                "/v1/chat/completions",
                headers=headers,
                json={
                    **body,
                    "stream":True,
                    "stream_options":{
                        "include_usage":True
                    },
                },
            ) as stream:

                stream.raise_for_status()

                assert "data: [DONE]" in list(
                    stream.iter_lines()
                )

            print("Streaming gateway request: PASSED")

            pii = client.post(
                "/v1/chat/completions",
                headers=headers,
                json={
                    **body,
                    "messages":[{
                        "role":"user",
                        "content":(
                            "Reply OK without repeating "
                            "this email: test@example.com"
                        ),
                    }],
                },
            )

            pii.raise_for_status()

            configured = client.patch(
                f"/api/teams/{team_id}/guardrails",
                headers=admin,
                json={
                    "blocked_topics":["forbidden-test-topic"],
                    "cache_enabled":True,
                    "cache_threshold":0.9,
                    "cache_ttl":3600,
                },
            )

            configured.raise_for_status()

            blocked = client.post(
                "/v1/chat/completions",
                headers=headers,
                json={
                    **body,
                    "messages":[{
                        "role":"user",
                        "content":"Discuss forbidden-test-topic",
                    }],
                },
            )

            assert blocked.status_code == 403

            print("Blocked request: PASSED")

            deadline = time.monotonic()+30

            rows = []

            while time.monotonic() < deadline:

                response = client.get(
                    "/api/traces",
                    headers=admin,
                    params={"team_id":team_id},
                )

                response.raise_for_status()

                rows = response.json()

                if len(rows) >= 5:
                    break

                time.sleep(0.5)

            assert len(rows) >= 5, (
                f"Expected five traces, found {len(rows)}"
            )

            print("Asynchronous trace persistence: PASSED")

            assert any(
                row["fallback_count"] >= 1
                for row in rows
            )

            assert any(
                row["status_code"] == 403
                for row in rows
            )

            assert any(
                row["pii_redactions"] >= 1
                for row in rows
            )

            assert any(
                row["input_tokens"] > 0
                for row in rows
            )

            assert any(
                row["metadata"].get("stream_finished")
                for row in rows
            )

            assert "test@example.com" not in json.dumps(rows)

            print("Fallback and error tracing: PASSED")
            print("Provider usage tracing: PASSED")
            print("Trace privacy: PASSED")

            analytics = client.get(
                "/api/analytics/overview",
                headers=admin,
                params={"team_id":team_id},
            )

            analytics.raise_for_status()

            metrics = analytics.json()

            assert metrics["total_requests"] >= 5
            assert metrics["p95_latency_ms"] > 0
            assert float(metrics["spend_inr"]) > 0
            assert metrics["error_rate"] > 0

            print("Dashboard metrics: PASSED")
            print("Requests:",metrics["total_requests"])
            print("p50 latency ms:",metrics["p50_latency_ms"])
            print("p95 latency ms:",metrics["p95_latency_ms"])
            print("Spend INR:",metrics["spend_inr"])
            print("Error rate:",metrics["error_rate"])

            health = client.get(
                "/api/observability/health",
                headers=admin,
            )

            health.raise_for_status()

            assert health.json()["persisted"] >= 5

            print("Trace pipeline health: PASSED")
            print("ALL LIVE OBSERVABILITY CHECKS PASSED")

    finally:

        if team_id:
            asyncio.run(cleanup(team_id))


if __name__ == "__main__":

    main()