import asyncio

import pytest

from backend.observability.instrumentation import (
    measured_call,
    trace_event,
)

from backend.observability.pipeline import TracePipeline

from types import SimpleNamespace


def test_trace_nonblocking_enqueue():

    pipeline = TracePipeline(None)

    pipeline.offer({"request_id":"test"})

    assert pipeline.queue.qsize() == 1
    assert pipeline.enqueued == 1


def test_trace_queue_saturation():

    pipeline = TracePipeline(None)

    pipeline.queue = asyncio.Queue(maxsize=1)

    pipeline.offer({"id":1})
    pipeline.offer({"id":2})

    assert pipeline.enqueued == 1
    assert pipeline.dropped == 1


@pytest.mark.asyncio
async def test_provider_timing():

    request = SimpleNamespace(
        state=SimpleNamespace()
    )

    await measured_call(
        request,
        asyncio.sleep(0.01)
    )

    assert request.state.trace_provider_ms > 0


def test_event_recording():

    request = SimpleNamespace(
        state=SimpleNamespace()
    )

    trace_event(
        request,
        "provider_attempt",
        provider="groq",
    )

    assert (
        request.state.trace_events[0]["provider"]
        == "groq"
    )