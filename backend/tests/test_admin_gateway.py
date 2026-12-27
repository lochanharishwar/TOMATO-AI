import asyncio
from uuid import UUID, uuid4

from fastapi.testclient import TestClient

from backend.authentication.security import create_admin_token
from backend.database.connection import create_database_pool
from backend.main import app


async def cleanup(team_id):
    db = await create_database_pool()
    try:
        await db.execute(
            "DELETE FROM teams WHERE id=$1",
            UUID(team_id),
        )
    finally:
        await db.close()


def test_admin_gateway_controls():

    team_id = None

    admin = {
        "Authorization": "Bearer " + create_admin_token()
    }

    base = "/api/admin/gateway"

    try:
        with TestClient(app) as client:

            assert client.get(base).status_code == 401

            result = client.post(
                "/api/teams",
                headers=admin,
                json={
                    "name": "Gateway UI Test " + uuid4().hex[:8],
                    "budget_inr": 20,
                    "rpm": 60,
                },
            )

            result.raise_for_status()
            team_id = result.json()["team_id"]

            settings = {
                "routing_policy": "fastest",
                "status": "active",
                "budget_inr": 50,
                "token_budget": 50000,
                "rpm_limit": 30,
                "blocked_topics": ["test-topic"],
                "cache_enabled": True,
                "cache_threshold": 0.97,
                "cache_ttl": 900,
            }

            response = client.patch(
                f"{base}/teams/{team_id}",
                headers=admin,
                json=settings,
            )

            response.raise_for_status()

            response = client.get(base, headers=admin)
            response.raise_for_status()

            data = response.json()

            team = next(
                item for item in data["teams"]
                if item["id"] == team_id
            )

            assert team["routing_policy"] == "fastest"
            assert team["rpm_limit"] == 30
            assert team["cache_ttl"] == 900
            assert float(team["budget_inr"]) == 50

            assert {"gemini", "groq"} <= {
                item["name"] for item in data["providers"]
            }

            response = client.post(
                f"{base}/teams/{team_id}/keys",
                headers=admin,
                json={"name": "Verification Key"},
            )

            response.raise_for_status()
            key = response.json()

            auth = {
                "Authorization": "Bearer " + key["api_key"]
            }

            assert client.get(
                "/v1/models",
                headers=auth,
            ).status_code == 200

            records = client.get(
                base,
                headers=admin,
            ).json()["keys"]

            assert all(
                "key_hash" not in item
                and "api_key" not in item
                for item in records
            )

            response = client.post(
                f"{base}/teams/{team_id}/keys/{key['id']}/revoke",
                headers=admin,
            )

            response.raise_for_status()

            assert client.get(
                "/v1/models",
                headers=auth,
            ).status_code in (401, 403)

    finally:
        if team_id:
            asyncio.run(cleanup(team_id))