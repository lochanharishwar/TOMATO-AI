from backend.observability.instrumentation import measured_chunks
from backend.prompts.service import resolve_prompt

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

import json

import anyio

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse, StreamingResponse

from backend.authentication.team_auth import require_team
from backend.budgets.accounting import (
    finish_reservation,
    normalize_usage,
)
from backend.budgets.rate_limiter import enforce_rate_limit
from backend.core.config import get_settings
from backend.gateway.schemas import ChatRequest
from backend.routing.engine import execute

router = APIRouter(prefix="/v1", tags=["AI Gateway"])


def sse(data):
    return (
        "data: "
        + json.dumps(data, ensure_ascii=False)
        + "\n\n"
    )


async def stream_response(result, include_usage, request):
    latest_usage = None
    settled = False

    def format_chunk(chunk):
        nonlocal latest_usage

        payload = dict(chunk)

        if normalize_usage(payload.get("usage")) is not None:
            latest_usage = payload["usage"]

        if not include_usage:
            payload.pop("usage", None)

            if not payload.get("choices"):
                return None

        return sse(payload)

    try:
        first = format_chunk(result.first_chunk)

        if first:
            yield first

        async for chunk in measured_chunks(request,result.iterator):
            formatted = format_chunk(chunk)

            if formatted:
                yield formatted

        await finish_reservation(
            result.db,
            result.reservation,
            usage=latest_usage,
        )

        settled = True

        await result.breaker.report(
            result.permit,
            True,
        )

        yield "data: [DONE]" + chr(10) * 2

    except Exception:
        if not settled:
            await result.breaker.report(
                result.permit,
                False,
            )

        yield sse({
            "error": {
                "message": "Provider stream interrupted",
                "type": "stream_error",
            }
        })

    finally:
        with anyio.CancelScope(shield=True):

            try:
                if not settled:
                    await finish_reservation(
                        result.db,
                        result.reservation,
                        usage=latest_usage,
                        reason="Stream ended without confirmed usage",
                    )

            finally:
                try:
                    await result.iterator.aclose()
                finally:
                    await result.adapter.close()



@router.post("/chat/completions")
async def chat_completions(
    body: ChatRequest,
    request: Request,
    team=Depends(require_team),
):
    settings = get_settings()
    db = request.app.state.db

    request.state.trace_requested_model = body.model
    request.state.trace_message_count = len(body.messages)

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

    raw_messages, prompt_options, prompt_headers = (
        await resolve_prompt(
            request,
            team,
            body.messages,
        )
    )

    messages, options, pii_count = enforce_guardrails(
        raw_messages,
        {
            **body.provider_options(),
            **prompt_options,
        },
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
            request.state.trace_model = (
                cache_result.response.get("model")
                or body.model
            )
            request.state.cache_similarity = cache_result.similarity

            return JSONResponse(
                content=cached_response(cache_result.response),
                headers={
                    **rate_headers, **prompt_headers,
                    "X-Tomato-Cache": "hit",
                    "X-Tomato-Cache-Match": (
                        cache_result.match_type or "unknown"
                    ),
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

    request.state.trace_model = result.model

    headers = {
        **rate_headers, **prompt_headers,

        "X-Tomato-Provider": result.provider,

        "X-Tomato-Fallback-Count": str(result.fallback_count),

        "X-Tomato-Cache": (
            cache_result.status if cache_result else "bypass"
        ),

        "X-Tomato-PII-Redactions": str(pii_count),

        "X-Tomato-Schema-Repaired": str(repaired).lower(),
    }

    if (
        cache_result is not None
        and cache_result.similarity is not None
    ):
        headers["X-Tomato-Cache-Similarity"] = str(
            cache_result.similarity
        )

    if body.stream and validator is None:

        include_usage = bool(
            (body.stream_options or {}).get("include_usage")
        )

        headers.update({
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        })

        return StreamingResponse(
            stream_response(result, include_usage, request),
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

            yield "data: [DONE]" + chr(10) * 2

        return StreamingResponse(
            validated_stream(),
            media_type="text/event-stream",
            headers=headers,
        )

    if (
        cache_result is not None
        and result.fallback_count == 0
    ):
        headers["X-Tomato-Cache-Write"] = await store(
            db,
            team,
            cache_result,
            result.response,
            result.model,
        )

    elif cache_result is not None:
        headers["X-Tomato-Cache-Write"] = "skipped_fallback"

    return JSONResponse(
        content=result.response,
        headers=headers,
    )


@router.get("/models")
async def models(
    request: Request,
    team=Depends(require_team),
):
    rows = await request.app.state.db.fetch(
        """
        SELECT name, model
        FROM providers
        WHERE enabled = TRUE
          AND model IS NOT NULL
        ORDER BY priority
        """
    )

    return {
        "object": "list",
        "data": [
            {
                "id": row["model"],
                "object": "model",
                "created": 0,
                "owned_by": row["name"],
            }
            for row in rows
        ],
    }
