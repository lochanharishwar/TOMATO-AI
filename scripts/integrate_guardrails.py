from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

path = ROOT / "backend" / "gateway" / "router.py"

source = path.read_text(encoding="utf-8")

imports = """
from backend.guardrails.policy import enforce_guardrails
from backend.guardrails.structured import (
    build_validator,
    complete_structured,
)
from backend.cache.service import (
    eligible,
    lookup,
    store,
    cached_response,
    record_metric,
)
"""

if "from backend.guardrails.policy import" not in source:
    source = imports + "\n" + source

start = source.index('@router.post("/chat/completions")')
end = source.index('@router.get("/models")', start)

handler = '''
@router.post("/chat/completions")
async def chat_completions(
    body: ChatRequest,
    request: Request,
    team=Depends(require_team),
):
    settings = get_settings()
    db = request.app.state.db

    allowed_roles = {
        "system", "user", "assistant", "tool", "developer"
    }

    for message in body.messages:

        if message.get("role") not in allowed_roles:
            raise HTTPException(400, "Invalid message role")

        content = message.get("content")

        if isinstance(content, list):
            if any(
                not isinstance(part, dict)
                or part.get("type") != "text"
                for part in content
            ):
                raise HTTPException(
                    400, "Only text content is supported"
                )

        elif content is not None and not isinstance(content, str):
            raise HTTPException(400, "Invalid message content")

    rate_headers = await enforce_rate_limit(request, team)

    if (
        team["spent_inr"] + team["reserved_inr"] >= team["budget_inr"]
        or team["tokens_used"] + team["reserved_tokens"] >= team["token_budget"]
    ):
        raise HTTPException(
            429, "Team token or INR budget exceeded"
        )

    messages, options, pii_count = enforce_guardrails(
        body.messages,
        body.provider_options(),
        team,
    )

    request.state.pii_redactions = pii_count

    response_format = options.pop("response_format", None)

    validator = build_validator(response_format)

    if validator and body.tools:
        raise HTTPException(
            400,
            "Structured JSON output and tools cannot be combined",
        )

    chaos_provider = None

    if settings.enable_chaos_testing:

        chaos = request.headers.get("X-Tomato-Chaos", "")

        if chaos.startswith("fail-provider="):
            chaos_provider = chaos.split("=", 1)[1].strip()

            if chaos_provider not in ("gemini", "groq"):
                raise HTTPException(400, "Unknown chaos provider")

    bypass = (
        request.headers.get("X-Tomato-Cache", "").lower()
        == "bypass"
    )

    cache_result = None

    request.state.cache_hit = False
    request.state.cache_similarity = None
    request.state.schema_repaired = False

    if eligible(
        body, messages, pii_count,
        chaos_provider, team, bypass,
    ):

        cache_result = await lookup(
            db, team, body, messages, options
        )

        if cache_result.response is not None:
            request.state.cache_hit = True
            request.state.cache_similarity = cache_result.similarity

            return JSONResponse(
                content=cached_response(cache_result.response),
                headers={
                    **rate_headers,
                    "X-Tomato-Cache": "hit",
                    "X-Tomato-Cache-Similarity": str(
                        cache_result.similarity
                    ),
                    "X-Tomato-Provider": "cache",
                    "X-Tomato-Fallback-Count": "0",
                    "X-Tomato-Accounting": "cache_hit",
                    "X-Tomato-Cost-INR": "0",
                    "X-Tomato-Total-Tokens": "0",
                    "X-Tomato-PII-Redactions": str(pii_count),
                },
            )

    else:
        await record_metric(db, team["id"], "bypass")

    repaired = False

    if validator is not None:

        result, repaired = await complete_structured(
            request=request,
            team=team,
            model=body.model,
            messages=messages,
            options=options,
            validator=validator,
            chaos_provider=chaos_provider,
        )

        request.state.schema_repaired = repaired

    else:
        result = await execute(
            request=request,
            team=team,
            model=body.model,
            messages=messages,
            options=options,
            stream=body.stream,
            chaos_provider=chaos_provider,
        )

    headers = {
        **rate_headers,

        "X-Tomato-Provider": result.provider,

        "X-Tomato-Fallback-Count": str(result.fallback_count),

        "X-Tomato-Cache": (
            cache_result.status if cache_result else "bypass"
        ),

        "X-Tomato-PII-Redactions": str(pii_count),

        "X-Tomato-Schema-Repaired": str(repaired).lower(),
    }

    if body.stream and validator is None:

        include_usage = bool(
            (body.stream_options or {}).get("include_usage")
        )

        headers.update({
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        })

        return StreamingResponse(
            stream_response(result, include_usage),
            media_type="text/event-stream",
            headers=headers,
        )

    accounting = result.accounting

    headers["X-Tomato-Accounting"] = accounting["status"]

    if accounting["status"] == "accounted":

        headers["X-Tomato-Cost-INR"] = str(
            accounting["cost_inr"]
        )

        headers["X-Tomato-Total-Tokens"] = str(
            accounting["total_tokens"]
        )

    if body.stream and validator is not None:

        # Structured responses must be fully validated before
        # exposing JSON content to the client.

        headers["X-Tomato-Streaming-Mode"] = "validated-buffered"

        async def validated_stream():
            import time
            import uuid

            chunk_id = (
                result.response.get("id")
                or "chatcmpl-" + uuid.uuid4().hex
            )

            base = {
                "id": chunk_id,
                "object": "chat.completion.chunk",
                "created": int(time.time()),
                "model": result.model,
            }

            yield sse({
                **base,
                "choices": [{
                    "index": 0,
                    "delta": {"role": "assistant"},
                    "finish_reason": None,
                }],
            })

            yield sse({
                **base,
                "choices": [{
                    "index": 0,
                    "delta": {
                        "content": result.response["choices"][0]["message"]["content"]
                    },
                    "finish_reason": None,
                }],
            })

            yield sse({
                **base,
                "choices": [{
                    "index": 0,
                    "delta": {},
                    "finish_reason": "stop",
                }],
            })

            if (body.stream_options or {}).get("include_usage"):
                yield sse({
                    **base,
                    "choices": [],
                    "usage": result.response.get("usage"),
                })

            yield "data: [DONE]\\\\n\\\\n"

        return StreamingResponse(
            validated_stream(),
            media_type="text/event-stream",
            headers=headers,
        )

    if (
        cache_result is not None
        and result.fallback_count == 0
    ):
        await store(
            db,
            team,
            cache_result,
            result.response,
            result.model,
        )

    return JSONResponse(
        content=result.response,
        headers=headers,
    )


'''

source = source[:start] + handler + source[end:]

path.write_text(source, encoding="utf-8")

main = ROOT / "backend" / "main.py"
source = main.read_text(encoding="utf-8")

if "from backend.guardrails.router import" not in source:
    source = (
        "from backend.guardrails.router "
        "import router as guardrails_router\n"
        + source
    )

if "app.include_router(guardrails_router)" not in source:

    source = source.replace(
        "app.include_router(budgets_router)",
        "app.include_router(budgets_router)\n"
        "app.include_router(guardrails_router)",
    )

if '"X-Tomato-Cache",' not in source:
    source = source.replace(
        '"X-Tomato-Chaos",',
        '"X-Tomato-Chaos",\n'
        '        "X-Tomato-Cache",',
    )

for header in [
    "X-Tomato-Cache",
    "X-Tomato-Cache-Similarity",
    "X-Tomato-PII-Redactions",
    "X-Tomato-Schema-Repaired",
    "X-Tomato-Streaming-Mode",
]:
    exposed = source.index("expose_headers=[")

    if f'"{header}",' not in source[exposed:]:
        source = source.replace(
            '"X-Tomato-Fallback-Count",',
            '"X-Tomato-Fallback-Count",\n'
            f'        "{header}",',
        )

main.write_text(source, encoding="utf-8")

print("Gateway guardrails and cache integration completed.")