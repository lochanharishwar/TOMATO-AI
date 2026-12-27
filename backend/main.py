from backend.guardrails.router import router as guardrails_router
from backend.budgets.router import router as budgets_router
from backend.gateway.router import router as gateway_router
from backend.control_plane.teams import router as teams_router

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from starlette.exceptions import HTTPException

from backend.authentication.router import router as auth_router
from backend.core.config import get_settings
from backend.core.errors import (
    http_error_handler,
    internal_error_handler,
    validation_error_handler,
)
from backend.core.health import router as health_router
from backend.core.lifespan import lifespan
from backend.core.middleware import RequestTrackingMiddleware

settings = get_settings()

app = FastAPI(
    title=settings.app_name,
    description="Multi-provider AI gateway and control plane",
    version="0.1.0",
    debug=False,
    lifespan=lifespan,
)

app.add_middleware(RequestTrackingMiddleware)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=False,
    allow_methods=[
        "GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"
    ],
    allow_headers=[
        "Authorization",
        "Content-Type",
        "X-Tomato-Chaos",
        "X-Tomato-Cache",
    ],
    expose_headers=[
        "X-Request-ID",
        "X-Response-Start-Ms",
        "X-Tomato-Provider",
        "X-Tomato-Fallback-Count",
        "X-Tomato-Prompt-Variables",
        "X-Tomato-Prompt-Version-ID",
        "X-Tomato-Prompt-Version",
        "X-Tomato-Prompt-ID",
        "X-Tomato-Streaming-Mode",
        "X-Tomato-Schema-Repaired",
        "X-Tomato-PII-Redactions",
        "X-Tomato-Cache-Similarity",
        "X-Tomato-Cache",
        "Retry-After",
        "X-Tomato-Total-Tokens",
        "X-Tomato-Cost-INR",
        "X-Tomato-Accounting",
        "X-RateLimit-Remaining",
        "X-RateLimit-Limit",
    ],
)

app.add_exception_handler(
    HTTPException,
    http_error_handler,
)

app.add_exception_handler(
    RequestValidationError,
    validation_error_handler,
)

app.add_exception_handler(
    Exception,
    internal_error_handler,
)

app.include_router(health_router)
app.include_router(auth_router)
app.include_router(gateway_router)
app.include_router(teams_router)
app.include_router(budgets_router)
app.include_router(guardrails_router)


@app.get("/", tags=["System"])
async def root():
    return {
        "name": settings.app_name,
        "version": "0.1.0",
        "documentation": "/docs",
        "health": "/health",
        "readiness": "/ready",
    }

from backend.prompts.router import router as prompts_router
from backend.evaluations.router import router as evaluations_router
from backend.evaluations.worker import attach_worker

app.include_router(prompts_router)
app.include_router(evaluations_router)
attach_worker(app)


from backend.observability.router import router as observability_router
from backend.observability.middleware import TraceMiddleware
from backend.observability.pipeline import attach_trace_pipeline

app.include_router(observability_router)
app.add_middleware(TraceMiddleware)
attach_trace_pipeline(app)


from backend.agents.router import router as agent_router

app.include_router(agent_router)


from backend.control_plane.admin_gateway import router as admin_gateway_router
app.include_router(admin_gateway_router)
