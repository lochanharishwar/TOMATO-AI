import json
import time
import uuid

from datetime import datetime, timezone

from backend.guardrails.policy import redact_text


class TraceMiddleware:

    def __init__(self, app):

        self.app = app

    async def __call__(self, scope, receive, send):

        if (
            scope["type"] != "http"
            or scope["path"].rstrip("/")
            != "/v1/chat/completions"
        ):

            await self.app(scope,receive,send)
            return

        started = time.perf_counter()
        created_at = datetime.now(timezone.utc).isoformat()

        status_code = 500
        headers = {}
        ttft_ms = None
        stream_error = False
        stream_finished = False
        stream_started = False

        async def traced_send(message):

            nonlocal status_code,headers
            nonlocal ttft_ms,stream_error
            nonlocal stream_finished,stream_started

            if message["type"] == "http.response.start":

                status_code = message["status"]

                headers = {
                    key.decode().lower(): value.decode(
                        errors="replace"
                    )
                    for key,value in message.get(
                        "headers",[]
                    )
                }

                stream_started = (
                    "text/event-stream"
                    in headers.get("content-type","")
                )

            elif (
                message["type"] == "http.response.body"
                and stream_started
            ):

                # Inspect SSE metadata only.
                # Never retain generated text.

                for line in message.get("body",b"").splitlines():

                    if not line.startswith(b"data: "):
                        continue

                    data = line[6:]

                    if data == b"[DONE]":

                        stream_finished = True
                        continue

                    try:

                        event = json.loads(data)

                        if event.get("error"):

                            stream_error = True
                            continue

                        if ttft_ms is None:

                            for choice in event.get("choices",[]):

                                delta = choice.get("delta") or {}

                                if (
                                    delta.get("content")
                                    or delta.get("tool_calls")
                                ):

                                    ttft_ms = (
                                        time.perf_counter()-started
                                    )*1000

                                    break

                    except (ValueError,TypeError):

                        pass

            await send(message)

        failed = False

        try:

            await self.app(
                scope,
                receive,
                traced_send,
            )

        except BaseException:

            failed = True
            raise

        finally:

            state = scope.get("state",{})

            team = state.get("team") or {}

            request_id = (
                state.get("request_id")
                or headers.get("x-request-id")
                or headers.get("x-tomato-request-id")
                or uuid.uuid4().hex
            )

            latency = (
                time.perf_counter()-started
            )*1000

            provider_ms = float(
                state.get("trace_provider_ms",0)
            )

            error = (
                failed
                or status_code >= 400
                or stream_error
                or (
                    stream_started
                    and not stream_finished
                )
            )

            model,_ = redact_text(str(
                state.get("trace_model")
                or state.get("trace_requested_model")
                or "unknown"
            ))

            cache_status = headers.get(
                "x-tomato-cache","bypass"
            )

            record = {
                "request_id":str(request_id),

                "team_id":(
                    str(team["id"])
                    if team.get("id")
                    else None
                ),

                "api_key_id":(
                    str(team["api_key_id"])
                    if team.get("api_key_id")
                    else None
                ),

                "provider":headers.get(
                    "x-tomato-provider","unknown"
                ),

                "model":model,

                "routing_policy":team.get(
                    "routing_policy","unknown"
                ),

                "status":"error" if error else "success",
                "status_code":status_code,

                "latency_ms":latency,

                "ttft_ms":ttft_ms,

                "gateway_overhead_ms":max(
                    0.0,latency-provider_ms
                ),

                "cache_hit":bool(
                    state.get("cache_hit",False)
                ),

                "cache_similarity":state.get(
                    "cache_similarity"
                ),

                "fallback_count":int(
                    headers.get(
                        "x-tomato-fallback-count","0"
                    )
                ),

                "pii_redactions":int(
                    state.get("pii_redactions",0)
                ),

                "request_body":{
                    "model":model,
                    "stream":stream_started,
                    "message_count":state.get(
                        "trace_message_count",0
                    ),
                },

                "response_body":{
                    "status_code":status_code,
                    "stream_finished":stream_finished,
                },

                "error_message":(
                    "Stream interrupted"
                    if stream_error
                    else "Request failed"
                    if error
                    else None
                ),

                "metadata":{
                    "provider_ms":provider_ms,
                    "cache_status":cache_status,
                    "cache_match":headers.get(
                        "x-tomato-cache-match"
                    ),
                    "events":state.get(
                        "trace_events",[]
                    ),
                    "schema_repaired":state.get(
                        "schema_repaired",False
                    ),
                    "prompt_version_id":state.get(
                        "prompt_version_id"
                    ),
                    "stream_finished":stream_finished,
                },

                "created_at":created_at,
            }

            # Observability must not block or break
            # the actual gateway request.

            try:

                application = scope.get("app")

                if application is not None:

                    pipeline = getattr(
                        application.state,
                        "trace_pipeline",
                        None,
                    )

                    if pipeline is not None:

                        pipeline.offer(record)

            except Exception:

                pass