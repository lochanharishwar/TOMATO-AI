from pathlib import Path

from starlette.applications import Starlette
from starlette.responses import FileResponse
from starlette.routing import Route, Mount
from starlette.staticfiles import StaticFiles

from backend.main import app as api

DIST = Path("/app/frontend/dist")

if not DIST.exists():
    DIST = (
        Path(__file__).resolve().parents[1]
        / "frontend/dist"
    )

INDEX = DIST / "index.html"

if not INDEX.is_file():
    raise RuntimeError("Production frontend build is missing")


async def index(request):

    return FileResponse(
        INDEX,
        headers={"Cache-Control": "no-cache"},
    )


pages = [
    "/",
    "/login",
    "/gateway",
    "/prompts",
    "/traces",
    "/agent",
    "/playground",
    "/documentation",
]

frontend = Starlette(
    routes=[
        *[
            Route(path, index, methods=["GET", "HEAD"])
            for path in pages
        ],
        Mount(
            "/",
            app=StaticFiles(
                directory=DIST,
                html=True,
            ),
        ),
    ]
)


class ProductionApplication:

    async def __call__(self, scope, receive, send):

        if scope["type"] != "http":

            await api(scope, receive, send)
            return

        path = scope.get("path", "")

        api_route = (
            path == "/api"
            or path.startswith("/api/")
            or path == "/v1"
            or path.startswith("/v1/")
            or path in (
                "/health",
                "/ready",
                "/docs",
                "/redoc",
                "/openapi.json",
            )
            or path.startswith("/docs/")
        )

        if api_route:
            await api(scope, receive, send)
            return

        if scope.get("method") in ("GET", "HEAD"):
            await frontend(scope, receive, send)
            return

        await api(scope, receive, send)


app = ProductionApplication()