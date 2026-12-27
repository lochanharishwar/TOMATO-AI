import json
import asyncpg

from backend.core.config import get_settings


async def configure_connection(connection):
    for data_type in ("json", "jsonb"):
        await connection.set_type_codec(
            data_type,
            encoder=json.dumps,
            decoder=json.loads,
            schema="pg_catalog",
        )


async def create_database_pool():
    settings = get_settings()

    url = settings.database_url.get_secret_value().replace(
        "postgresql+asyncpg://",
        "postgresql://",
        1,
    )

    return await asyncpg.create_pool(
        dsn=url,
        min_size=2,
        max_size=15,
        command_timeout=30,
        init=configure_connection,
    )