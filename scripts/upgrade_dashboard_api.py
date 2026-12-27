from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

path = ROOT / "backend/observability/router.py"
source = path.read_text(encoding="utf-8")

start = source.index('@router.get("/analytics/overview")')
end = source.index('@router.get("/traces")',start)

replacement = '''
@router.get("/analytics/overview")
async def analytics(
    request: Request,
    hours: int = Query(24,ge=1,le=720),
    team_id: UUID | None = None,
    provider: str | None = None,
    offset_hours: int = Query(0,ge=0,le=720),
):
    db = request.app.state.db

    args = (hours,team_id,provider,offset_hours)

    period = """
        created_at >= NOW()-make_interval(
            hours=>($1::int+$4::int)
        )
        AND created_at < NOW()-make_interval(hours=>$4)
        AND ($2::uuid IS NULL OR team_id=$2)
        AND ($3::text IS NULL OR provider=$3)
    """

    metrics = await db.fetchrow(
        f"""
        SELECT
            COUNT(*) AS total_requests,
            COUNT(*) FILTER(
                WHERE status='success'
            ) AS successful_requests,
            COUNT(*) FILTER(
                WHERE status='error'
            ) AS errors,
            COALESCE(AVG(latency_ms),0)
                AS average_latency_ms,
            COALESCE(
                percentile_cont(0.50)
                WITHIN GROUP(ORDER BY latency_ms),0
            ) AS p50_latency_ms,
            COALESCE(
                percentile_cont(0.95)
                WITHIN GROUP(ORDER BY latency_ms),0
            ) AS p95_latency_ms,
            COALESCE(
                percentile_cont(0.95)
                WITHIN GROUP(ORDER BY gateway_overhead_ms),0
            ) AS p95_gateway_overhead_ms,
            COUNT(*) FILTER(
                WHERE cache_hit
            ) AS cache_hits,
            COUNT(*) FILTER(
                WHERE metadata->>'cache_status'
                    IN ('hit','miss')
            ) AS cache_eligible_requests,
            COUNT(*) FILTER(
                WHERE fallback_count>0
            ) AS fallback_requests,
            COALESCE(SUM(pii_redactions),0)
                AS pii_redactions
        FROM request_traces
        WHERE {period}
        """,
        *args,
    )

    spend = await db.fetchrow(
        f"""
        SELECT
            COALESCE(SUM(cost_inr),0) AS spend_inr,
            COALESCE(SUM(total_tokens),0) AS total_tokens,
            COALESCE(SUM(input_tokens),0) AS input_tokens,
            COALESCE(SUM(output_tokens),0) AS output_tokens
        FROM usage_ledger
        WHERE status='accounted' AND {period}
        """,
        *args,
    )

    teams = await db.fetch(
        """
        SELECT t.id AS team_id,
               t.name,
               COALESCE(SUM(l.cost_inr),0) AS spend_inr,
               COALESCE(SUM(l.total_tokens),0) AS total_tokens
        FROM teams t
        LEFT JOIN usage_ledger l
          ON l.team_id=t.id
         AND l.status='accounted'
         AND l.created_at >= NOW()-make_interval(
             hours=>($1::int+$4::int)
         )
         AND l.created_at < NOW()-make_interval(hours=>$4)
         AND ($3::text IS NULL OR l.provider=$3)
        WHERE ($2::uuid IS NULL OR t.id=$2)
        GROUP BY t.id,t.name
        ORDER BY spend_inr DESC
        """,
        *args,
    )

    providers = await db.fetch(
        f"""
        SELECT provider,
               COUNT(*) AS requests,
               AVG(latency_ms) AS average_latency_ms,
               COUNT(*) FILTER(
                   WHERE status='error'
               ) AS errors,
               COALESCE(SUM(cost_inr),0) AS cost_inr
        FROM request_traces
        WHERE {period}
        GROUP BY provider
        ORDER BY requests DESC
        """,
        *args,
    )

    timeline = await db.fetch(
        f"""
        SELECT date_trunc(
                   CASE WHEN $1::int<=48
                        THEN 'hour' ELSE 'day' END,
                   created_at
               ) AS timestamp,
               COUNT(*) AS requests,
               AVG(latency_ms) AS average_latency_ms,
               COALESCE(SUM(cost_inr),0) AS spend_inr,
               COALESCE(SUM(input_tokens+output_tokens),0)
                   AS total_tokens
        FROM request_traces
        WHERE {period}
        GROUP BY 1
        ORDER BY 1
        """,
        *args,
    )

    result = dict(metrics)

    result["error_rate"] = (
        100*result["errors"]/result["total_requests"]
        if result["total_requests"] else 0
    )

    result["cache_hit_rate"] = (
        100*result["cache_hits"]/result["cache_eligible_requests"]
        if result["cache_eligible_requests"] else 0
    )

    return {
        "hours":hours,
        **result,
        **dict(spend),
        "teams":[dict(row) for row in teams],
        "providers":[dict(row) for row in providers],
        "timeline":[dict(row) for row in timeline],
    }


'''

source = source[:start]+replacement+source[end:]

if "hours: int | None = Query(None,ge=1,le=720)" not in source:

    source = source.replace(
        "    offset: int = Query(0,ge=0),",
        "    offset: int = Query(0,ge=0),\n"
        "    hours: int | None = Query(None,ge=1,le=720),",
        1,
    )

    source = source.replace(
        "        ORDER BY r.created_at DESC\n"
        "        LIMIT $5 OFFSET $6",

        "          AND ($7::integer IS NULL OR "
        "r.created_at>=NOW()-make_interval(hours=>$7))\n"
        "        ORDER BY r.created_at DESC\n"
        "        LIMIT $5 OFFSET $6",
        1,
    )

    source = source.replace(
        "        limit,\n        offset,",
        "        limit,\n        offset,\n        hours,",
        1,
    )

path.write_text(source,encoding="utf-8")

print("Dashboard provider, team and period filters installed.")
print("Previous-period comparison installed.")
print("Token breakdown metrics installed.")