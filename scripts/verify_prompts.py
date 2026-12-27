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

            response = client.post(
                "/api/auth/login",
                json={
                    "password":
                    settings.admin_password.get_secret_value()
                },
            )

            response.raise_for_status()

            admin = {
                "Authorization":
                "Bearer " + response.json()["access_token"]
            }

            def post(path, body):

                response = client.post(
                    path,
                    headers=admin,
                    json=body,
                )

                response.raise_for_status()

                return response.json()

            team = post(
                "/api/teams",
                {
                    "name":"Prompt Evaluation Verification",
                    "budget_inr":50,
                    "rpm":120,
                },
            )

            team_id = team["team_id"]

            prompt = post(
                "/api/prompts",
                {
                    "team_id":team_id,
                    "name":"Refund Classification",
                },
            )

            prompt_id = prompt["id"]

            v1 = post(
                f"/api/prompts/{prompt_id}/versions",
                {
                    "system_prompt": (
                        "Classify refund requests. "
                        "Return only APPROVE or DENY."
                    ),
                    "user_prompt":"{{case}}",
                    "max_tokens":1024,
                },
            )

            v2 = post(
                f"/api/prompts/{prompt_id}/versions",
                {
                    "system_prompt": (
                        "Approve paid, eligible orders delivered "
                        "within seven days. Deny all other orders. "
                        "Return only APPROVE or DENY."
                    ),
                    "user_prompt":"Order details: {{case}}",
                    "max_tokens":1024,
                },
            )

            assert v1["version"] == 1
            assert v2["version"] == 2

            print("Prompt versioning: PASSED")

            post(
                f"/api/prompts/{prompt_id}/versions/1/promote",
                {},
            )

            dataset = post(
                "/api/datasets",
                {
                    "team_id":team_id,
                    "name":"Refund Policy Cases",
                },
            )

            dataset_id = dataset["id"]

            for case, expected in [
                (
                    "Paid eligible order delivered two days ago.",
                    "APPROVE",
                ),
                (
                    "Paid order delivered forty-five days ago.",
                    "DENY",
                ),
            ]:

                post(
                    f"/api/datasets/{dataset_id}/items",
                    {
                        "input":{"case":case},
                        "expected_output":expected,
                    },
                )

            print("Evaluation dataset: PASSED")

            run = post(
                "/api/evals/runs",
                {
                    "dataset_id":dataset_id,
                    "prompt_version_ids":[
                        v1["id"],v2["id"],
                    ],
                },
            )

            print("Background evaluation queued:", run["id"])

            deadline = time.monotonic() + 180

            while time.monotonic() < deadline:

                result = client.get(
                    f'/api/evals/runs/{run["id"]}',
                    headers=admin,
                )

                result.raise_for_status()

                detail = result.json()

                if detail["status"] in (
                    "completed","failed"
                ):
                    break

                time.sleep(2)

            else:

                raise RuntimeError("Evaluation timed out")

            assert detail["status"] == "completed", detail.get("summary")

            assert detail["completed_cases"] == 8

            assert len(
                detail["summary"]["comparisons"]
            ) == 4

            for comparison in detail["summary"]["comparisons"]:

                print(
                    "Version:", comparison["version"],
                    "| Model:", comparison["model"],
                    "| Accuracy:", comparison["accuracy"],
                    "| Latency ms:", round(
                        comparison["average_latency_ms"],2
                    ),
                    "| INR:", comparison["cost_inr"],
                    "| Errors:", comparison["errors"],
                )

            assert all(
                row["errors"] == 0
                for row in detail["summary"]["comparisons"]
            )

            print("Real two-provider evaluation: PASSED")

            post(
                f"/api/prompts/{prompt_id}/versions/2/promote",
                {},
            )

            response = client.post(
                "/v1/chat/completions",
                headers={
                    "Authorization":
                        "Bearer " + team["api_key"],
                    "X-Tomato-Prompt-ID":prompt_id,
                    "X-Tomato-Prompt-Variables":json.dumps({
                        "case":"Paid eligible order delivered yesterday."
                    }),
                    "X-Tomato-Cache":"bypass",
                },
                json={
                    "model":settings.groq_model,
                    "messages":[{
                        "role":"user",
                        "content":"",
                    }],
                },
            )

            response.raise_for_status()

            assert (
                response.headers["X-Tomato-Prompt-Version"]
                == "2"
            )

            print("Production promotion without deploy: PASSED")

            print("ALL LIVE PROMPT EVALUATION CHECKS PASSED")

    finally:

        if team_id:
            asyncio.run(cleanup(team_id))


if __name__ == "__main__":
    main()