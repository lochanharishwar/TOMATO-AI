import asyncio
import uuid

from decimal import Decimal

import pytest

from fastapi import HTTPException

from backend.budgets.accounting import (
    calculate_cost,
    reserve_budget,
    finish_reservation,
)
from backend.database.connection import create_database_pool


def test_decimal_cost_calculation():
    cost = calculate_cost(
        1000,
        500,
        Decimal("80"),
        Decimal("400"),
    )

    assert cost == Decimal("0.28000000")


@pytest.mark.asyncio
async def test_atomic_concurrent_reservations():
    pool = await create_database_pool()

    team_id = None
    request_id = "test-" + uuid.uuid4().hex

    try:
        team_id = await pool.fetchval(
            """
            INSERT INTO teams (
                name, slug, budget_inr, token_budget
            )
            VALUES ($1, $2, $3, $4)
            RETURNING id
            """,
            "Accounting Test",
            request_id,
            Decimal("100"),
            500,
        )

        route = {
            "name": "test",
            "model": "test",
            "input_cost_per_million_inr": Decimal("80"),
            "output_cost_per_million_inr": Decimal("400"),
        }

        async def attempt():
            try:
                return await reserve_budget(
                    pool,
                    {"id": team_id},
                    request_id,
                    route,
                    [{"role": "user", "content": "Hello"}],
                    {"max_tokens": 100},
                )

            except HTTPException as exc:
                assert exc.status_code == 429
                return None

        results = await asyncio.gather(
            attempt(),
            attempt(),
        )

        successful = [
            result for result in results
            if result is not None
        ]

        assert len(successful) == 1

        reservation = successful[0]

        usage = {
            "prompt_tokens": 20,
            "completion_tokens": 10,
            "total_tokens": 30,
        }

        expected_cost = calculate_cost(
            20,
            10,
            Decimal("80"),
            Decimal("400"),
        )

        await finish_reservation(
            pool,
            reservation,
            usage=usage,
        )

        # Repeating settlement must not double-count usage.
        await finish_reservation(
            pool,
            reservation,
            usage=usage,
        )

        row = await pool.fetchrow(
            """
            SELECT tokens_used, spent_inr,
                   reserved_tokens, reserved_inr
            FROM teams WHERE id = $1
            """,
            team_id,
        )

        assert row["tokens_used"] == 30
        assert row["spent_inr"] == expected_cost
        assert row["reserved_tokens"] == 0
        assert row["reserved_inr"] == Decimal("0")

    finally:
        if team_id is not None:
            await pool.execute(
                "DELETE FROM teams WHERE id = $1",
                team_id,
            )

        await pool.close()