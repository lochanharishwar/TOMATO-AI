from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

path = ROOT / "backend/routing/engine.py"
source = path.read_text(encoding="utf-8")

if "from backend.observability.instrumentation" not in source:

    source = (
        "from backend.observability.instrumentation "
        "import measured_call, trace_event\n"
        + source
    )

    replacements = [

        (
            """        if chaos_provider == name:
            continue""",

            """        if chaos_provider == name:
            trace_event(request,"chaos_skip",provider=name)
            continue""",
        ),

        (
            """            if permit < 0:
                break""",

            """            if permit < 0:
                trace_event(request,"circuit_open",provider=name)
                break""",
        ),

        (
            """                adapter = ProviderClient(name)""",

            """                trace_event(
                    request,
                    "provider_attempt",
                    provider=name,
                    attempt=attempt+1,
                    model=route["model"],
                )

                adapter = ProviderClient(name)""",
        ),

        (
            """                    first = await asyncio.wait_for(
                        anext(iterator),
                        timeout=timeout,
                    )""",

            """                    first = await measured_call(
                        request,
                        asyncio.wait_for(
                            anext(iterator),
                            timeout=timeout,
                        ),
                    )

                    trace_event(
                        request,
                        "stream_started",
                        provider=name,
                    )""",
        ),

        (
            """                response = await asyncio.wait_for(
                    adapter.complete(
                        route["model"],
                        messages,
                        **options,
                    ),
                    timeout=timeout,
                )""",

            """                response = await measured_call(
                    request,
                    asyncio.wait_for(
                        adapter.complete(
                            route["model"],
                            messages,
                            **options,
                        ),
                        timeout=timeout,
                    ),
                )""",
        ),

        (
            """                status = error_status(exc)""",

            """                status = error_status(exc)

                trace_event(
                    request,
                    "provider_failed",
                    provider=name,
                    error_type=type(exc).__name__,
                    status_code=status,
                )""",
        ),

        (
            """                return RoutedResult(""",

            """                trace_event(
                    request,
                    "provider_succeeded",
                    provider=name,
                )

                return RoutedResult(""",
        ),
    ]

    for old,new in replacements:

        if old not in source:

            raise RuntimeError(
                "Routing instrumentation marker missing"
            )

        source = source.replace(old,new,1)

    path.write_text(source,encoding="utf-8")

print("Provider timing and routing events connected.")

path = ROOT / "backend/gateway/router.py"

source = path.read_text(encoding="utf-8")

if "import measured_chunks" not in source:

    source = (
        "from backend.observability.instrumentation "
        "import measured_chunks\n"
        + source
    )

    source = source.replace(
        "async def stream_response(result, include_usage):",
        "async def stream_response(result, include_usage, request):",
        1,
    )

    source = source.replace(
        "async for chunk in result.iterator:",
        "async for chunk in measured_chunks(request,result.iterator):",
        1,
    )

    source = source.replace(
        "stream_response(result, include_usage),",
        "stream_response(result, include_usage, request),",
        1,
    )

    marker = "    allowed_roles = {"

    source = source.replace(
        marker,
        """    request.state.trace_requested_model = body.model
    request.state.trace_message_count = len(body.messages)

""" + marker,
        1,
    )

    marker = "    headers = {\n        **rate_headers"

    if marker not in source:

        raise RuntimeError("Gateway headers marker missing")

    source = source.replace(
        marker,

        """    request.state.trace_model = result.model

""" + marker,
        1,
    )

    marker = "            request.state.cache_hit = True"

    source = source.replace(
        marker,
        marker + """
            request.state.trace_model = (
                cache_result.response.get("model")
                or body.model
            )""",
        1,
    )

    path.write_text(source,encoding="utf-8")

print("Gateway trace metadata connected.")

path = ROOT / "backend/main.py"

source = path.read_text(encoding="utf-8")

if "attach_trace_pipeline(app)" not in source:

    source += """

from backend.observability.router import router as observability_router
from backend.observability.middleware import TraceMiddleware
from backend.observability.pipeline import attach_trace_pipeline

app.include_router(observability_router)
app.add_middleware(TraceMiddleware)
attach_trace_pipeline(app)
"""

    path.write_text(source,encoding="utf-8")

print("Asynchronous trace pipeline registered.")
print("Analytics and trace APIs registered.")