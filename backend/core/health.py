from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

router = APIRouter(tags=["Health"])


@router.get("/health")
async def health():
    return {
        "status": "ok",
        "service": "tomato-ai",
        "version": "0.1.0",
    }


@router.get("/ready")
async def readiness(request: Request):
    checks = {
        "postgresql": False,
        "redis": False,
    }

    try:
        async with request.app.state.db.acquire(timeout=3) as conn:
            checks["postgresql"] = (
                await conn.fetchval("SELECT 1", timeout=3) == 1
            )
    except Exception:
        pass

    try:
        checks["redis"] = bool(
            await request.app.state.redis.ping()
        )
    except Exception:
        pass

    ready = all(checks.values())

    return JSONResponse(
        status_code=200 if ready else 503,
        content={
            "status": "ready" if ready else "degraded",
            "services": checks,
        },
    )