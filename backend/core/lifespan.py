from contextlib import asynccontextmanager
from fastapi import FastAPI

from backend.database.connection import create_database_pool
from backend.database.redis_client import create_redis_client


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.db = await create_database_pool()

    try:
        app.state.redis = await create_redis_client()

        try:
            yield
        finally:
            await app.state.redis.aclose()

    finally:
        await app.state.db.close()