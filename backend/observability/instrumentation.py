import time


def trace_event(request, event, **metadata):

    state = request.state

    events = getattr(state, "trace_events", None)

    if events is None:

        events = []
        state.trace_events = events

    if len(events) < 50:

        events.append({
            "event": event,
            "timestamp": time.time(),
            **metadata,
        })


async def measured_call(request, awaitable):

    started = time.perf_counter()

    try:

        return await awaitable

    finally:

        elapsed = (time.perf_counter()-started)*1000

        request.state.trace_provider_ms = (
            getattr(
                request.state,
                "trace_provider_ms",
                0.0,
            ) + elapsed
        )


async def measured_chunks(request, iterator):

    while True:

        try:

            chunk = await measured_call(
                request,
                anext(iterator),
            )

        except StopAsyncIteration:

            break

        yield chunk