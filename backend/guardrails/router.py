from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from backend.authentication.security import require_admin

router = APIRouter(prefix="/api", tags=["Guardrails and Cache"])


class GuardrailUpdate(BaseModel):
    blocked_topics: list[str] = Field(
        default_factory=list,
        max_length=100,
    )

    cache_enabled: bool = True

    cache_threshold: float = Field(
        default=0.95,
        ge=0.50,
        le=1,
    )

    cache_ttl: int = Field(
        default=3600,
        ge=1,
        le=86400,
    )


@router.get("/guardrails")
async def guardrails(
    request: Request,
    admin=Depends(require_admin),
):
    rows = await request.app.state.db.fetch(
        """
        SELECT id, name, blocked_topics,
               pii_redaction, cache_enabled,
               cache_threshold, cache_ttl
        FROM teams
        ORDER BY name
        """
    )

    return [dict(row) for row in rows]


@router.patch("/teams/{team_id}/guardrails")
async def update_guardrails(
    team_id: UUID,
    body: GuardrailUpdate,
    request: Request,
    admin=Depends(require_admin),
):
    async with request.app.state.db.acquire() as conn:
        async with conn.transaction():

            row = await conn.fetchrow(
                """
                UPDATE teams
                SET blocked_topics = $2,
                    pii_redaction = TRUE,
                    cache_enabled = $3,
                    cache_threshold = $4,
                    cache_ttl = $5,
                    updated_at = NOW()
                WHERE id = $1
                RETURNING id, name, blocked_topics,
                          pii_redaction, cache_enabled,
                          cache_threshold, cache_ttl
                """,
                team_id,
                body.blocked_topics,
                body.cache_enabled,
                body.cache_threshold,
                body.cache_ttl,
            )

            if row is None:
                raise HTTPException(404, "Team not found")

            await conn.execute(
                """
                DELETE FROM semantic_cache
                WHERE team_id = $1
                """,
                team_id,
            )

    return dict(row)


@router.get("/cache/metrics")
async def cache_metrics(
    request: Request,
    admin=Depends(require_admin),
):
    rows = await request.app.state.db.fetch(
        """
        SELECT t.id AS team_id,
               t.name,
               COALESCE(m.hits, 0) AS hits,
               COALESCE(m.misses, 0) AS misses,
               COALESCE(m.errors, 0) AS errors,
               COALESCE(m.bypasses, 0) AS bypasses,

               CASE
                   WHEN COALESCE(m.hits, 0)
                        + COALESCE(m.misses, 0) = 0
                   THEN 0

                   ELSE ROUND(
                       100.0 * m.hits /
                       (m.hits + m.misses),
                       2
                   )
               END AS hit_rate

        FROM teams t
        LEFT JOIN cache_metrics m ON m.team_id = t.id

        ORDER BY t.name
        """
    )

    return [dict(row) for row in rows]


@router.delete("/teams/{team_id}/cache")
async def purge_cache(
    team_id: UUID,
    request: Request,
    admin=Depends(require_admin),
):
    result = await request.app.state.db.execute(
        """
        DELETE FROM semantic_cache
        WHERE team_id = $1
        """,
        team_id,
    )

    return {
        "deleted": int(result.split()[-1]),
    }