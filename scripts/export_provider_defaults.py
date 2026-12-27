import asyncio
import json

from pathlib import Path

from backend.database.connection import create_database_pool

ROOT = Path(__file__).resolve().parents[1]


async def main():

    db = await create_database_pool()

    try:

        rows = await db.fetch("""
            SELECT name,
                   model,
                   enabled,
                   priority,
                   quality_score,
                   average_latency_ms,
                   input_cost_per_million_inr,
                   output_cost_per_million_inr,
                   timeout_seconds,
                   max_retries,
                   circuit_threshold,
                   cooldown_seconds
            FROM providers
            WHERE name IN ('gemini', 'groq')
            ORDER BY name
        """)

        providers = [dict(row) for row in rows]

        if len(providers) != 2:
            raise RuntimeError("Two provider configurations required")

        for provider in providers:

            if not provider["model"]:
                raise RuntimeError("Provider model not configured")

            if (
                provider["input_cost_per_million_inr"] is None
                or provider["output_cost_per_million_inr"] is None
            ):
                raise RuntimeError("Provider pricing not configured")

        path = ROOT / "deployment/provider_defaults.json"

        path.write_text(
            json.dumps(providers, indent=2, default=str),
            encoding="utf-8",
        )

        print("Non-secret provider configurations exported.")

        for provider in providers:
            print(provider["name"], provider["model"])

    finally:
        await db.close()


if __name__ == "__main__":
    asyncio.run(main())