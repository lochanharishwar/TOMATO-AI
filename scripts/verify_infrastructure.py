import asyncio
import os

import asyncpg
import redis.asyncio as redis
from dotenv import load_dotenv

load_dotenv()

async def main():
    database_url = os.environ["DATABASE_URL"].replace(
        "postgresql+asyncpg://",
        "postgresql://",
        1,
    )

    connection = await asyncpg.connect(database_url)

    try:
        version = await connection.fetchval("SELECT version()")

        tables = await connection.fetchval(
            "SELECT COUNT(*) FROM information_schema.tables "
            "WHERE table_schema = 'public' "
            "AND table_type = 'BASE TABLE'"
        )

        vector_version = await connection.fetchval(
            "SELECT extversion FROM pg_extension "
            "WHERE extname = 'vector'"
        )

        providers = await connection.fetch(
            "SELECT name FROM providers ORDER BY priority"
        )

        orders = await connection.fetchval(
            "SELECT COUNT(*) FROM orders"
        )

        print("PostgreSQL: CONNECTED")
        print("Database version:", version.split(",")[0])
        print("Database tables:", tables)
        print("pgvector version:", vector_version)
        print("Configured provider records:",
              ", ".join(row["name"] for row in providers))
        print("Mock orders:", orders)

        assert vector_version is not None
        assert tables >= 15
        assert len(providers) >= 2
        assert orders >= 5

    finally:
        await connection.close()

    client = redis.from_url(
        os.environ["REDIS_URL"],
        decode_responses=True,
    )

    try:
        assert await client.ping()

        await client.set(
            "tomato:healthcheck",
            "ok",
            ex=60,
        )

        assert await client.get("tomato:healthcheck") == "ok"
        await client.delete("tomato:healthcheck")

        print("Redis: CONNECTED")
        print("Redis read/write test: PASSED")

    finally:
        await client.aclose()

asyncio.run(main())