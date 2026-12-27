import asyncio
import json
import logging
import uuid

from contextlib import asynccontextmanager
from datetime import datetime
from uuid import UUID

log = logging.getLogger("tomato.traces")

STREAM = "tomato:traces:v1"
GROUP = "tomato-trace-writers"


def optional_uuid(value):

    try:
        return UUID(str(value))

    except (ValueError, TypeError):
        return None


class TracePipeline:

    def __init__(self, app):

        self.app = app
        self.queue = asyncio.Queue(maxsize=4096)

        self.consumer = uuid.uuid4().hex

        self.enqueued = 0
        self.published = 0
        self.persisted = 0
        self.dropped = 0
        self.errors = 0

    def offer(self, record):

        try:

            self.queue.put_nowait(record)
            self.enqueued += 1

        except asyncio.QueueFull:

            self.dropped += 1

    async def publish(self):

        redis = self.app.state.redis

        while True:

            record = await self.queue.get()

            try:

                for attempt in range(5):

                    try:

                        await redis.xadd(
                            STREAM,
                            {
                                "payload": json.dumps(
                                    record,
                                    ensure_ascii=False,
                                )
                            },
                            maxlen=100000,
                            approximate=True,
                        )

                        self.published += 1
                        break

                    except Exception:

                        self.errors += 1

                        if attempt == 4:
                            self.dropped += 1

                        else:
                            await asyncio.sleep(
                                0.15 * 2 ** attempt
                            )

            finally:

                self.queue.task_done()

    async def persist(self, record):

        db = self.app.state.db

        usage = await db.fetchrow(
            """
            SELECT
                COALESCE(SUM(input_tokens) FILTER(
                    WHERE status='accounted'
                ),0) AS input_tokens,

                COALESCE(SUM(output_tokens) FILTER(
                    WHERE status='accounted'
                ),0) AS output_tokens,

                COALESCE(SUM(cost_inr) FILTER(
                    WHERE status='accounted'
                ),0) AS cost_inr,

                COUNT(*) FILTER(
                    WHERE status='uncertain'
                ) AS uncertain_attempts

            FROM usage_ledger
            WHERE request_id=$1
            """,
            record["request_id"],
        )

        metadata = record["metadata"]

        metadata["uncertain_attempts"] = int(
            usage["uncertain_attempts"]
        )

        await db.execute(
            """
            INSERT INTO request_traces(
                request_id,
                team_id,
                api_key_id,
                provider,
                model,
                routing_policy,
                status,
                status_code,
                input_tokens,
                output_tokens,
                cost_inr,
                latency_ms,
                ttft_ms,
                gateway_overhead_ms,
                cache_hit,
                cache_similarity,
                fallback_count,
                pii_redactions,
                request_body,
                response_body,
                error_message,
                metadata,
                created_at
            )
            VALUES(
                $1,
                (SELECT id FROM teams WHERE id=$2),
                (SELECT id FROM api_keys WHERE id=$3),
                $4,$5,$6,$7,$8,$9,$10,
                $11,$12,$13,$14,$15,$16,
                $17,$18,$19,$20,$21,$22,$23
            )
            ON CONFLICT(request_id) DO NOTHING
            """,

            record["request_id"],
            optional_uuid(record["team_id"]),
            optional_uuid(record["api_key_id"]),
            record["provider"],
            record["model"],
            record["routing_policy"],
            record["status"],
            record["status_code"],
            int(usage["input_tokens"]),
            int(usage["output_tokens"]),
            usage["cost_inr"],
            record["latency_ms"],
            record["ttft_ms"],
            record["gateway_overhead_ms"],
            record["cache_hit"],
            record["cache_similarity"],
            record["fallback_count"],
            record["pii_redactions"],
            record["request_body"],
            record["response_body"],
            record["error_message"],
            metadata,
            datetime.fromisoformat(
                record["created_at"]
            ),
        )

    async def process_messages(self, messages):

        redis = self.app.state.redis

        for message_id, fields in messages:

            raw = (
                fields.get("payload")
                or fields.get(b"payload")
            )

            if raw is None:

                await redis.xack(
                    STREAM,GROUP,message_id
                )

                continue

            try:

                record = json.loads(raw)

                await self.persist(record)

                await redis.xack(
                    STREAM,GROUP,message_id
                )

                self.persisted += 1

            except Exception as exc:

                self.errors += 1

                log.warning(
                    "Trace persistence failed: %s",
                    type(exc).__name__,
                )

                # No acknowledgement. The pending
                # record can be recovered later.

    async def consume(self):

        redis = self.app.state.redis

        while True:

            try:

                try:

                    await redis.xgroup_create(
                        STREAM,
                        GROUP,
                        id="0-0",
                        mkstream=True,
                    )

                except Exception as exc:

                    if "BUSYGROUP" not in str(exc):
                        raise

                while True:

                    # Recover abandoned pending entries.

                    claimed = await redis.xautoclaim(
                        STREAM,
                        GROUP,
                        self.consumer,
                        min_idle_time=30000,
                        start_id="0-0",
                        count=25,
                    )

                    if claimed and claimed[1]:

                        await self.process_messages(
                            claimed[1]
                        )

                    batches = await redis.xreadgroup(
                        GROUP,
                        self.consumer,
                        {STREAM: ">"},
                        count=25,
                        block=1000,
                    )

                    for _, messages in batches:

                        await self.process_messages(
                            messages
                        )

            except asyncio.CancelledError:

                raise

            except Exception as exc:

                self.errors += 1

                log.warning(
                    "Trace consumer error: %s",
                    type(exc).__name__,
                )

                await asyncio.sleep(1)


def attach_trace_pipeline(app):

    original = app.router.lifespan_context

    @asynccontextmanager
    async def lifespan(application):

        async with original(application) as state:

            pipeline = TracePipeline(application)

            application.state.trace_pipeline = pipeline

            producer = asyncio.create_task(
                pipeline.publish()
            )

            consumer = asyncio.create_task(
                pipeline.consume()
            )

            try:

                yield state

            finally:

                try:
                    await asyncio.wait_for(
                        pipeline.queue.join(),
                        timeout=3,
                    )

                except TimeoutError:
                    pass

                producer.cancel()
                consumer.cancel()

                await asyncio.gather(
                    producer,
                    consumer,
                    return_exceptions=True,
                )

    app.router.lifespan_context = lifespan