import asyncio
import json
import logging
import time
import uuid

from contextlib import asynccontextmanager
from decimal import Decimal
from uuid import UUID

import httpx

from backend.authentication.security import (
    generate_api_key,
    hash_api_key,
)

from backend.evaluations.scoring import score_output
from backend.guardrails.policy import sanitize

log = logging.getLogger("tomato.evaluations")


async def claim_job(db, worker_id):

    return await db.fetchrow(
        """
        WITH candidate AS (
            SELECT id
            FROM evaluation_runs
            WHERE status='queued'
               OR (
                   status='running'
                   AND lease_until < NOW()
               )
            ORDER BY created_at
            FOR UPDATE SKIP LOCKED
            LIMIT 1
        )
        UPDATE evaluation_runs r
        SET status='running',
            worker_id=$1,
            lease_until=NOW()+INTERVAL '5 minutes'
        FROM candidate
        WHERE r.id=candidate.id
        RETURNING r.*
        """,
        worker_id,
    )


async def heartbeat(db, run_id, worker_id):

    result = await db.execute(
        """
        UPDATE evaluation_runs
        SET lease_until=NOW()+INTERVAL '5 minutes'
        WHERE id=$1 AND worker_id=$2
        """,
        run_id,
        worker_id,
    )

    if result != "UPDATE 1":
        raise RuntimeError("Evaluation lease lost")


async def run_case(
    client, key, version, item, route
):

    started = time.perf_counter()

    provider = route["name"]
    model = route["model"]

    score = 0.0
    cost = Decimal("0")
    accounting_known = False
    actual = ""
    error = None
    request_id = None

    try:

        response = await client.post(
            "/v1/chat/completions",
            headers={
                "Authorization": "Bearer " + key,
                "X-Tomato-Cache": "bypass",
                "X-Tomato-Prompt-ID": str(
                    version["prompt_id"]
                ),
                "X-Tomato-Prompt-Version": str(
                    version["version"]
                ),
                "X-Tomato-Prompt-Variables": json.dumps(
                    item["input"],
                    ensure_ascii=True,
                ),
            },
            json={
                "model": route["model"],
                "messages": [{
                    "role": "user",
                    "content": "",
                }],
                **version["configuration"],
            },
        )

        request_id = response.headers.get("X-Request-ID")

        provider = response.headers.get(
            "X-Tomato-Provider",
            provider,
        )

        amount = response.headers.get(
            "X-Tomato-Cost-INR"
        )

        if amount is not None:
            cost = Decimal(amount)
            accounting_known = True

        if response.status_code != 200:

            error = f"Gateway HTTP {response.status_code}"

        else:

            data = response.json()

            model = data.get("model") or model

            actual = (
                data["choices"][0]["message"].get("content")
                or ""
            )

            if provider != route["name"]:

                error = "Provider fallback during evaluation"

            elif not accounting_known:

                error = "Provider usage accounting unavailable"

            else:

                score = score_output(
                    actual,
                    item["expected_output"],
                )

    except Exception as exc:

        error = type(exc).__name__

    actual, _ = sanitize(actual)

    return {
        "provider": provider,
        "model": model,
        "actual_output": {"content": actual},
        "score": score,
        "passed": score == 1.0 and error is None,
        "latency_ms": (time.perf_counter()-started)*1000,
        "cost_inr": cost,
        "error": error,
        "accounting_known": accounting_known,
        "request_id": request_id,
    }


async def summarize(db, run_id):

    rows = await db.fetch(
        """
        SELECT v.version,
               r.requested_model AS model,
               COUNT(*) AS cases,
               AVG(r.score) AS accuracy,
               AVG(r.latency_ms) AS average_latency_ms,
               SUM(r.cost_inr) AS cost_inr,
               COUNT(*) FILTER(
                   WHERE r.error_message IS NOT NULL
               ) AS errors,
               COUNT(*) FILTER(
                   WHERE NOT r.accounting_known
               ) AS unknown_cost_cases
        FROM evaluation_results r
        JOIN prompt_versions v
          ON v.id=r.prompt_version_id
        WHERE r.run_id=$1
        GROUP BY v.version,r.requested_model
        ORDER BY v.version,r.requested_model
        """,
        run_id,
    )

    return {
        "comparisons": [
            {
                **dict(row),
                "accuracy": float(row["accuracy"]),
                "average_latency_ms": float(
                    row["average_latency_ms"]
                ),
                "cost_inr": float(row["cost_inr"] or 0),
            }
            for row in rows
        ],
        "scoring": "deterministic_exact_match",
    }


async def execute_job(app, run, worker_id):

    db = app.state.db
    config = run["configuration"]
    run_id = run["id"]

    key = generate_api_key()

    key_id = await db.fetchval(
        """
        INSERT INTO api_keys(
            team_id,name,key_hash,key_prefix,
            active,expires_at
        )
        VALUES(
            $1,'Evaluation runner',$2,$3,
            TRUE,NOW()+INTERVAL '2 hours'
        )
        RETURNING id
        """,
        run["team_id"],
        hash_api_key(key),
        key[:8],
    )

    try:

        versions = await db.fetch(
            """
            SELECT * FROM prompt_versions
            WHERE id=ANY($1::uuid[])
            ORDER BY version
            """,
            [UUID(v) for v in config["version_ids"]],
        )

        items = await db.fetch(
            """
            SELECT * FROM dataset_items
            WHERE id=ANY($1::uuid[])
            ORDER BY id
            """,
            [UUID(i) for i in config["item_ids"]],
        )

        transport = httpx.ASGITransport(
            app=app,
            raise_app_exceptions=False,
        )

        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://tomato.internal",
        ) as client:

            for version in versions:
                for route in config["routes"]:
                    for item in items:

                        await heartbeat(
                            db,run_id,worker_id
                        )

                        exists = await db.fetchval(
                            """
                            SELECT EXISTS(
                                SELECT 1
                                FROM evaluation_results
                                WHERE run_id=$1
                                AND dataset_item_id=$2
                                AND prompt_version_id=$3
                                AND requested_model=$4
                            )
                            """,
                            run_id,
                            item["id"],
                            version["id"],
                            route["model"],
                        )

                        if exists:
                            continue

                        result = await run_case(
                            client,
                            key,
                            version,
                            item,
                            route,
                        )

                        await heartbeat(
                            db,run_id,worker_id
                        )

                        await db.execute(
                            """
                            INSERT INTO evaluation_results(
                                run_id,
                                dataset_item_id,
                                prompt_version_id,
                                requested_model,
                                provider,
                                model,
                                actual_output,
                                score,
                                passed,
                                latency_ms,
                                cost_inr,
                                error_message,
                                accounting_known,
                                gateway_request_id
                            )
                            VALUES(
                                $1,$2,$3,$4,$5,$6,$7,
                                $8,$9,$10,$11,$12,$13,$14
                            )
                            ON CONFLICT(
                                run_id,
                                dataset_item_id,
                                prompt_version_id,
                                requested_model
                            )
                            DO NOTHING
                            """,
                            run_id,
                            item["id"],
                            version["id"],
                            route["model"],
                            result["provider"],
                            result["model"],
                            result["actual_output"],
                            result["score"],
                            result["passed"],
                            result["latency_ms"],
                            result["cost_inr"],
                            result["error"],
                            result["accounting_known"],
                            result["request_id"],
                        )

        summary = await summarize(db, run_id)

        await db.execute(
            """
            UPDATE evaluation_runs
            SET status='completed',
                summary=$3,
                completed_at=NOW(),
                lease_until=NULL
            WHERE id=$1 AND worker_id=$2
            """,
            run_id,
            worker_id,
            summary,
        )

    finally:

        await db.execute(
            "UPDATE api_keys SET active=FALSE WHERE id=$1",
            key_id,
        )


async def worker_loop(app):

    worker_id = uuid.uuid4().hex

    while True:

        run = None

        try:

            run = await claim_job(
                app.state.db,
                worker_id,
            )

            if run is None:
                await asyncio.sleep(0.5)
                continue

            await execute_job(
                app, run, worker_id
            )

        except asyncio.CancelledError:

            if run is not None:

                await app.state.db.execute(
                    """
                    UPDATE evaluation_runs
                    SET status='queued',
                        lease_until=NULL
                    WHERE id=$1 AND worker_id=$2
                      AND status='running'
                    """,
                    run["id"],
                    worker_id,
                )

            raise

        except Exception as exc:

            log.warning(
                "Evaluation job failed: %s",
                type(exc).__name__,
            )

            if run is not None:

                await app.state.db.execute(
                    """
                    UPDATE evaluation_runs
                    SET status='failed',
                        summary=$3,
                        completed_at=NOW(),
                        lease_until=NULL
                    WHERE id=$1 AND worker_id=$2
                    """,
                    run["id"],
                    worker_id,
                    {"error": type(exc).__name__},
                )

            await asyncio.sleep(1)


def attach_worker(app):

    original_lifespan = app.router.lifespan_context

    @asynccontextmanager
    async def lifespan(application):

        async with original_lifespan(application) as state:

            task = asyncio.create_task(
                worker_loop(application)
            )

            try:

                yield state

            finally:

                task.cancel()

                await asyncio.gather(
                    task,
                    return_exceptions=True,
                )

    app.router.lifespan_context = lifespan