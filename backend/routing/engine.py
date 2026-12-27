from backend.observability.instrumentation import measured_call, trace_event
import asyncio
import random

from dataclasses import dataclass

import anyio
import httpx

from fastapi import HTTPException
from openai import APIConnectionError, APITimeoutError

from backend.budgets.accounting import (
    reserve_budget,
    finish_reservation,
)
from backend.providers.client import ProviderClient
from backend.routing.circuit_breaker import CircuitBreaker
from backend.routing.policy import select_routes


def error_status(exc):
    return getattr(exc, "status_code", None) or getattr(
        getattr(exc, "response", None),
        "status_code",
        None,
    )


def retryable(exc):
    status = error_status(exc)

    return (
        isinstance(
            exc,
            (
                TimeoutError,
                APIConnectionError,
                APITimeoutError,
                httpx.TransportError,
            ),
        )
        or status in (401, 403, 408, 429)
        or (isinstance(status, int) and status >= 500)
    )


@dataclass
class RoutedResult:
    provider: str
    model: str
    fallback_count: int
    response: dict
    accounting: dict


@dataclass
class RoutedStream:
    provider: str
    model: str
    fallback_count: int

    adapter: object
    iterator: object
    first_chunk: dict

    breaker: CircuitBreaker
    permit: int

    db: object
    reservation: dict


async def execute(
    request,
    team,
    model,
    messages,
    options,
    stream=False,
    chaos_provider=None,
):
    db = request.app.state.db

    routes = await select_routes(
        db,
        team["routing_policy"],
        model,
    )

    if not routes:
        raise HTTPException(503, "No AI providers available")

    budget_rejected = False

    for index, route in enumerate(routes):

        name = route["name"]

        if chaos_provider == name:
            trace_event(request,"chaos_skip",provider=name)
            continue

        timeout = max(
            1,
            min(int(route["timeout_seconds"]), 60),
        )

        breaker = CircuitBreaker(
            request.app.state.redis,
            name,
            threshold=route["circuit_threshold"],
            cooldown=route["cooldown_seconds"],
        )

        retries = max(
            0,
            min(int(route["max_retries"]), 2),
        )

        for attempt in range(retries + 1):

            permit = await breaker.acquire(timeout)

            if permit < 0:
                trace_event(request,"circuit_open",provider=name)
                break

            try:
                reservation = await reserve_budget(
                    db,
                    team,
                    request.state.request_id,
                    route,
                    messages,
                    options,
                )

            except HTTPException as exc:
                if exc.status_code == 429:
                    budget_rejected = True
                    break

                raise

            adapter = None
            iterator = None
            handed_off = False
            attempted = False

            try:
                trace_event(
                    request,
                    "provider_attempt",
                    provider=name,
                    attempt=attempt+1,
                    model=route["model"],
                )

                adapter = ProviderClient(name)

                if stream:
                    iterator = adapter.stream(
                        route["model"],
                        messages,
                        **options,
                    )

                    attempted = True

                    first = await measured_call(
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
                    )

                    handed_off = True

                    return RoutedStream(
                        provider=name,
                        model=route["model"],
                        fallback_count=index,
                        adapter=adapter,
                        iterator=iterator,
                        first_chunk=first,
                        breaker=breaker,
                        permit=permit,
                        db=db,
                        reservation=reservation,
                    )

                attempted = True

                response = await measured_call(
                    request,
                    asyncio.wait_for(
                        adapter.complete(
                            route["model"],
                            messages,
                            **options,
                        ),
                        timeout=timeout,
                    ),
                )

            except asyncio.CancelledError:
                with anyio.CancelScope(shield=True):
                    await finish_reservation(
                        db,
                        reservation,
                        release=not attempted,
                        reason="Request cancelled",
                    )

                raise

            except Exception as exc:
                status = error_status(exc)

                trace_event(
                    request,
                    "provider_failed",
                    provider=name,
                    error_type=type(exc).__name__,
                    status_code=status,
                )

                definite_rejection = (
                    not attempted
                    or (
                        isinstance(status, int)
                        and 400 <= status < 500
                        and status != 408
                    )
                )

                await finish_reservation(
                    db,
                    reservation,
                    release=definite_rejection,
                    reason=type(exc).__name__,
                )

                recoverable = (
                    retryable(exc)
                    or isinstance(exc, StopAsyncIteration)
                )

                await breaker.report(
                    permit,
                    not recoverable,
                )

                if not recoverable:
                    raise HTTPException(
                        400,
                        "Provider rejected the request",
                    ) from None

            else:
                accounting = await finish_reservation(
                    db,
                    reservation,
                    usage=response.get("usage"),
                )

                await breaker.report(permit, True)

                trace_event(
                    request,
                    "provider_succeeded",
                    provider=name,
                )

                return RoutedResult(
                    provider=name,
                    model=route["model"],
                    fallback_count=index,
                    response=response,
                    accounting=accounting,
                )

            finally:
                if not handed_off and adapter is not None:
                    with anyio.CancelScope(shield=True):
                        try:
                            if iterator is not None:
                                await iterator.aclose()
                        finally:
                            await adapter.close()

            if attempt < retries:
                await asyncio.sleep(
                    0.15 * (2 ** attempt)
                    + random.uniform(0, 0.05)
                )

    if budget_rejected:
        raise HTTPException(
            429,
            "Team token or INR budget exceeded",
        )

    raise HTTPException(
        503,
        "All eligible AI providers are unavailable",
        headers={"Retry-After": "5"},
    )