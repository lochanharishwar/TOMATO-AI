import redis.asyncio as redis

from backend.core.config import get_settings


async def create_redis_client():
    settings = get_settings()

    client = redis.from_url(
        settings.redis_url.get_secret_value(),
        decode_responses=True,
        max_connections=100,
        socket_connect_timeout=5,
        socket_timeout=5,
        health_check_interval=30,
    )

    try:
        await client.ping()
    except Exception:
        await client.aclose()
        raise

    return client