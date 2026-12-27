import asyncio
import time

from uuid import UUID,uuid4

from fastapi.testclient import TestClient

from backend.core.config import get_settings
from backend.database.connection import create_database_pool
from backend.main import app

settings = get_settings()


async def create_order(order_id):

    pool = await create_database_pool()

    try:

        await pool.execute(
            """
            INSERT INTO orders(
                id,
                customer_name,
                product_name,
                amount_inr,
                status,
                payment_status,
                delivered_at,
                refundable
            )
            VALUES(
                $1,
                'Test Customer',
                'Test Headphones',
                2499,
                'delivered',
                'paid',
                NOW()-INTERVAL '2 days',
                TRUE
            )
            """,
            order_id,
        )

    finally:

        await pool.close()


async def check_refunds(order_id):

    pool = await create_database_pool()

    try:

        return await pool.fetchval(
            "SELECT COUNT(*) FROM refunds WHERE order_id=$1",
            order_id,
        )

    finally:

        await pool.close()


async def cleanup(team_id,order_id):

    pool = await create_database_pool()

    try:

        async with pool.acquire() as conn:

            async with conn.transaction():

                if team_id:

                    await conn.execute(
                        """
                        DELETE FROM agent_sessions
                        WHERE team_id=$1
                          AND order_id=$2
                        """,
                        UUID(team_id),
                        order_id,
                    )

                    await conn.execute(
                        "DELETE FROM teams WHERE id=$1",
                        UUID(team_id),
                    )

                await conn.execute(
                    "DELETE FROM refunds WHERE order_id=$1",
                    order_id,
                )

                await conn.execute(
                    "DELETE FROM orders WHERE id=$1",
                    order_id,
                )

    finally:

        await pool.close()


def main():

    team_id = None

    order_id = "ORD-TEST-"+uuid4().hex[:8]

    try:

        asyncio.run(create_order(order_id))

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
                "Bearer "+login.json()["access_token"]
            }

            def post(path,body):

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
                    "name":"Refund Agent Verification",
                    "budget_inr":50,
                    "rpm":120,
                },
            )

            team_id = team["team_id"]

            session = post(
                "/api/agent/sessions",
                {
                    "team_id":team_id,
                    "order_id":order_id,
                },
            )

            path = (
                f'/api/agent/sessions/{session["id"]}/chat'
            )

            first = post(
                path,
                {
                    "message":(
                        "Check my selected order and "
                        "tell me whether I can get a refund."
                    ),
                    "model":settings.groq_model,
                    "confirm_refund":False,
                },
            )

            print("Agent tools:",[
                event["name"]
                for event in first["tool_events"]
            ])

            assert first["error"] is None
            assert first["tool_events"]
            assert first["refund"] is None

            assert (
                asyncio.run(check_refunds(order_id)) == 0
            )

            print("Real order retrieval: PASSED")
            print("Confirmation protection: PASSED")

            second = post(
                path,
                {
                    "message":(
                        "I explicitly confirm the mock refund "
                        "for my selected order. Issue it now."
                    ),
                    "model":settings.groq_model,
                    "confirm_refund":True,
                },
            )

            print("Confirmed refund tools:",[
                event["name"]
                for event in second["tool_events"]
            ])

            assert second["refund"] is not None, (
                second["error"],
                second["tool_events"],
            )

            assert float(
                second["refund"]["amount_inr"]
            ) == 2499

            assert (
                asyncio.run(check_refunds(order_id)) == 1
            )

            print("Real LLM tool-driven mock refund: PASSED")

            third = post(
                path,
                {
                    "message":"Please refund the same order again.",
                    "model":settings.groq_model,
                    "confirm_refund":True,
                },
            )

            assert third["refund"] is None

            assert (
                asyncio.run(check_refunds(order_id)) == 1
            )

            print("Duplicate refund protection: PASSED")

            trace_ids = set(
                first["trace_ids"]+second["trace_ids"]
            )

            assert trace_ids

            deadline = time.monotonic()+20

            visible = False

            while time.monotonic() < deadline:

                response = client.get(
                    "/api/traces",
                    headers=admin,
                    params={"team_id":team_id},
                )

                response.raise_for_status()

                if any(
                    row["request_id"] in trace_ids
                    for row in response.json()
                ):

                    visible = True
                    break

                time.sleep(0.5)

            assert visible

            print("Agent gateway trace linkage: PASSED")

            assert (
                asyncio.run(check_refunds(order_id)) == 1
            )

            print("ALL LIVE REFUND AGENT CHECKS PASSED")

    finally:

        asyncio.run(cleanup(team_id,order_id))


if __name__ == "__main__":

    main()