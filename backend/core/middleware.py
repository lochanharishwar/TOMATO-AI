import time
import uuid

from starlette.datastructures import MutableHeaders


class RequestTrackingMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request_id = "req_" + uuid.uuid4().hex
        started = time.perf_counter()

        scope.setdefault("state", {})
        scope["state"]["request_id"] = request_id
        scope["state"]["started_at"] = started

        async def send_wrapper(message):
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)

                headers["X-Request-ID"] = request_id

                headers["X-Response-Start-Ms"] = str(
                    round(
                        (time.perf_counter() - started) * 1000,
                        3,
                    )
                )

                headers["X-Content-Type-Options"] = "nosniff"

            await send(message)

        await self.app(scope, receive, send_wrapper)