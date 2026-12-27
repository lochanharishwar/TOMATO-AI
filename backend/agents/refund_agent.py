import json
import time

from datetime import datetime, timezone

import httpx

from backend.authentication.security import (
    generate_api_key,
    hash_api_key,
)

from backend.agents.refund_tools import (
    TOOLS,
    execute_tool,
)

from backend.guardrails.policy import sanitize


SYSTEM_PROMPT = """
You are Tomato's refund-resolution assistant.

You work only with the selected mock order.

Retrieve the order and check refund eligibility using
your tools before answering refund questions.

Never invent order details, amounts or refund status.

Refunds require explicit user confirmation and eligibility.

When confirmation is false, do not issue a refund.
Check the order, explain eligibility and request confirmation.

When confirmation is true, use issue_refund if eligible.

The issue_refund tool is the source of truth for whether
a simulated refund was actually issued.

Never claim that real money was transferred.

If a tool rejects the refund, explain the rejection.

Use brief, clear customer-support language.
"""


async def run_agent(
    app,
    team_id,
    order_id,
    history,
    model="auto",
    confirmed=False,
):

    db = app.state.db

    key = generate_api_key()

    key_id = await db.fetchval(
        """
        INSERT INTO api_keys(
            team_id,name,key_hash,key_prefix,
            active,expires_at
        )
        VALUES(
            $1,'Refund agent',$2,$3,
            TRUE,NOW()+INTERVAL '30 minutes'
        )
        RETURNING id
        """,
        team_id,
        hash_api_key(key),
        key[:8],
    )

    messages = [
        {
            "role":"system",
            "content":(
                SYSTEM_PROMPT
                + f"\nSelected order: {order_id}"
                + f"\nExplicit confirmation: {confirmed}"
            ),
        },
        *history[-12:],
    ]

    tool_events = []
    trace_ids = []
    providers = []
    total_cost = 0.0
    unknown_cost_calls = 0

    refund = None
    eligibility = None
    reply = ""
    error = None

    started = time.perf_counter()

    try:

        transport = httpx.ASGITransport(
            app=app,
            raise_app_exceptions=False,
        )

        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://tomato.internal",
        ) as client:

            for step in range(6):

                response = await client.post(
                    "/v1/chat/completions",
                    headers={
                        "Authorization":"Bearer "+key,
                        "X-Tomato-Cache":"bypass",
                    },
                    json={
                        "model":model,
                        "messages":messages,
                        "tools":TOOLS,
                        "tool_choice":"auto",
                        "temperature":0,
                        "max_tokens":2048,
                    },
                )

                trace_id = (
                    response.headers.get("X-Request-ID")
                    or response.headers.get(
                        "X-Tomato-Request-ID"
                    )
                )

                if trace_id:

                    trace_ids.append(trace_id)

                provider = response.headers.get(
                    "X-Tomato-Provider"
                )

                if provider and provider not in providers:

                    providers.append(provider)

                amount = response.headers.get(
                    "X-Tomato-Cost-INR"
                )

                if amount is not None:

                    total_cost += float(amount)

                else:

                    unknown_cost_calls += 1

                if response.status_code != 200:

                    error = (
                        f"Gateway HTTP {response.status_code}"
                    )

                    break

                data = response.json()

                assistant = data["choices"][0]["message"]

                calls = assistant.get("tool_calls") or []

                if not calls:

                    reply = assistant.get("content") or ""

                    if not tool_events and step < 2:

                        messages.append({
                            "role":"user",
                            "content":(
                                "Use get_order and "
                                "check_refund_eligibility "
                                "before giving a refund decision."
                            ),
                        })

                        continue

                    if (
                        confirmed
                        and eligibility
                        and eligibility.get("eligible")
                        and refund is None
                        and step < 4
                    ):

                        messages.append({
                            "role":"user",
                            "content":(
                                "Refund confirmation is true. "
                                "Call issue_refund now."
                            ),
                        })

                        continue

                    break

                clean_calls = []

                for call in calls:

                    function = call["function"]

                    clean_calls.append({
                        "id":call["id"],
                        "type":"function",
                        "function":{
                            "name":function["name"],
                            "arguments":function["arguments"],
                        },
                    })

                messages.append({
                    "role":"assistant",
                    "content":assistant.get("content"),
                    "tool_calls":clean_calls,
                })

                for call in clean_calls:

                    function = call["function"]

                    name = function["name"]

                    try:

                        arguments = json.loads(
                            function["arguments"]
                        )

                    except (ValueError,TypeError):

                        arguments = {}

                    result = await execute_tool(
                        db,
                        name,
                        arguments,
                        order_id,
                        confirmed,
                        trace_id,
                    )

                    if name == "check_refund_eligibility":

                        eligibility = result

                    if (
                        name == "issue_refund"
                        and result.get("success")
                    ):

                        refund = result["refund"]

                    event,_ = sanitize({
                        "name":name,
                        "arguments":arguments,
                        "result":result,
                        "trace_id":trace_id,
                        "timestamp":datetime.now(
                            timezone.utc
                        ).isoformat(),
                    })

                    tool_events.append(event)

                    messages.append({
                        "role":"tool",
                        "tool_call_id":call["id"],
                        "content":json.dumps(
                            result,
                            ensure_ascii=False,
                        ),
                    })

            else:

                error = "Agent tool-call limit reached"

    except Exception as exc:

        error = type(exc).__name__

        column = getattr(exc,"column_name",None)

        if column:
            error += f" (column: {column})"


    finally:

        await db.execute(
            """
            UPDATE api_keys
            SET active=FALSE
            WHERE id=$1
            """,
            key_id,
        )

    if refund:

        reply = (
            reply.strip()
            + "\n\nVerified status: mock refund recorded."
        ).strip()

    elif error:

        reply = (
            "The agent could not complete the request. "
            "No new refund was confirmed."
        )

    else:

        reply = (
            reply.strip()
            + "\n\nVerified status: no new refund was issued."
        ).strip()

    reply,_ = sanitize(reply)

    return {
        "reply":reply,
        "refund":refund,
        "eligibility":eligibility,
        "needs_confirmation":bool(
            eligibility
            and eligibility.get("eligible")
            and not confirmed
            and refund is None
        ),
        "tool_events":tool_events,
        "trace_ids":trace_ids,
        "providers":providers,
        "cost_inr":round(total_cost,8),
        "unknown_cost_calls":unknown_cost_calls,
        "latency_ms":(
            time.perf_counter()-started
        )*1000,
        "error":error,
        "mock":True,
    }