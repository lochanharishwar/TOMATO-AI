import asyncio
import json
import os

from decimal import Decimal
from pathlib import Path

import asyncpg

ROOT = Path(__file__).resolve().parents[1]


async def connect():

    dsn = os.environ["DATABASE_URL"].replace(
        "postgresql+asyncpg://",
        "postgresql://",
        1,
    )

    for attempt in range(40):

        try:
            return await asyncpg.connect(
                dsn,
                timeout=10,
                command_timeout=120,
            )

        except Exception:

            if attempt == 39:
                raise RuntimeError(
                    "Database connection unavailable"
                ) from None

            await asyncio.sleep(2)


async def bootstrap():

    connection = await connect()

    try:

        await connection.execute(
            "SELECT pg_advisory_lock(864371)"
        )

        await connection.execute("""
            CREATE TABLE IF NOT EXISTS deployment_migrations (
                name TEXT PRIMARY KEY,
                applied_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            )
        """)

        for migration in sorted(
            (ROOT / "supabase/migrations").glob("*.sql")
        ):

            applied = await connection.fetchval(
                """
                SELECT EXISTS(
                    SELECT 1 FROM deployment_migrations
                    WHERE name=$1
                )
                """,
                migration.name,
            )

            if applied:
                continue

            print("Applying migration:", migration.name)

            await connection.execute(
                migration.read_text(encoding="utf-8-sig")
            )

            await connection.execute(
                """
                INSERT INTO deployment_migrations(name)
                VALUES($1)
                """,
                migration.name,
            )

        seed_applied = await connection.fetchval("""
            SELECT EXISTS(
                SELECT 1 FROM deployment_migrations
                WHERE name='seed.sql'
            )
        """)

        if not seed_applied:

            await connection.execute(
                (ROOT / "supabase/seed.sql").read_text(
                    encoding="utf-8-sig"
                )
            )

            await connection.execute("""
                INSERT INTO deployment_migrations(name)
                VALUES('seed.sql')
            """)

            print("Initial mock orders seeded.")

        providers = json.loads(
            (ROOT / "deployment/provider_defaults.json").read_text(
                encoding="utf-8"
            )
        )

        for provider in providers:

            name = provider["name"]

            expected_model = provider["model"]

            configured_model = os.environ.get(
                name.upper() + "_MODEL",
                expected_model,
            )

            if configured_model != expected_model:
                raise RuntimeError(
                    f"Pricing configuration requires review for {name}"
                )

            await connection.execute("""
                UPDATE providers
                SET model=$2,
                    enabled=$3,
                    priority=$4,
                    quality_score=$5,
                    average_latency_ms=$6,
                    input_cost_per_million_inr=$7,
                    output_cost_per_million_inr=$8,
                    timeout_seconds=$9,
                    max_retries=$10,
                    circuit_threshold=$11,
                    cooldown_seconds=$12,
                    pricing_basis=$13,
                    pricing_updated_at=NOW()
                WHERE name=$1
                  AND (
                      model IS NULL
                      OR input_cost_per_million_inr IS NULL
                      OR output_cost_per_million_inr IS NULL
                  )
            """,
                name,
                expected_model,
                provider["enabled"],
                provider["priority"],
                provider["quality_score"],
                provider["average_latency_ms"],
                Decimal(provider["input_cost_per_million_inr"]),
                Decimal(provider["output_cost_per_million_inr"]),
                provider["timeout_seconds"],
                provider["max_retries"],
                provider["circuit_threshold"],
                provider["cooldown_seconds"],
                "Configured local accounting rates; estimated cost",
            )

        await connection.execute("""
            INSERT INTO teams(
                name, slug, budget_inr, token_budget, rpm_limit
            )
            VALUES(
                'Demo Support', 'demo-support', 20, 100000, 30
            )
            ON CONFLICT(slug) DO NOTHING
        """)

        print("Database bootstrap complete.")

    finally:

        await connection.execute(
            "SELECT pg_advisory_unlock(864371)"
        )

        await connection.close()


if __name__ == "__main__":
    asyncio.run(bootstrap())