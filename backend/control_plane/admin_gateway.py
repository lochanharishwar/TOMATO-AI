from decimal import Decimal
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from backend.authentication.security import (
    require_admin,
    generate_api_key,
    hash_api_key,
)

router = APIRouter(
    prefix="/api/admin/gateway",
    tags=["Gateway Administration"],
    dependencies=[Depends(require_admin)],
)


class TeamSettings(BaseModel):
    routing_policy: Literal["cheapest", "fastest", "quality"]
    status: Literal["active", "suspended"]
    budget_inr: Decimal = Field(ge=0, le=1000000)
    token_budget: int = Field(ge=0, le=1000000000000)
    rpm_limit: int = Field(ge=1, le=10000)
    blocked_topics: list[str] = Field(max_length=100)
    cache_enabled: bool
    cache_threshold: float = Field(ge=0.5, le=1)
    cache_ttl: int = Field(ge=1, le=86400)


class KeyCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)


@router.get("")
async def gateway_configuration(request: Request):

    db = request.app.state.db

    teams = await db.fetch("""
        SELECT id, name, slug, status, routing_policy,
               budget_inr, spent_inr, token_budget,
               tokens_used, rpm_limit, blocked_topics,
               pii_redaction, cache_enabled,
               cache_threshold, cache_ttl,
               reserved_inr, reserved_tokens
        FROM teams
        ORDER BY name
    """)

    providers = await db.fetch("""
        SELECT name, display_name, model, enabled,
               priority, quality_score,
               average_latency_ms,
               input_cost_per_million_inr,
               output_cost_per_million_inr,
               timeout_seconds, max_retries,
               circuit_threshold, cooldown_seconds
        FROM providers
        ORDER BY priority
    """)

    keys = await db.fetch("""
        SELECT id, team_id, name, key_prefix,
               active, expires_at, last_used_at,
               created_at
        FROM api_keys
        ORDER BY created_at DESC
    """)

    metrics = await db.fetch("""
        SELECT team_id, hits, misses, errors, bypasses
        FROM cache_metrics
    """)

    return {
        "teams": [dict(row) for row in teams],
        "providers": [dict(row) for row in providers],
        "keys": [dict(row) for row in keys],
        "cache_metrics": [dict(row) for row in metrics],
    }


@router.patch("/teams/{team_id}")
async def configure_team(
    team_id: UUID,
    body: TeamSettings,
    request: Request,
):

    async with request.app.state.db.acquire() as conn:
        async with conn.transaction():

            previous = await conn.fetchrow("""
                SELECT routing_policy, blocked_topics,
                       cache_enabled, cache_threshold, cache_ttl
                FROM teams
                WHERE id = $1
                FOR UPDATE
            """, team_id)

            if previous is None:
                raise HTTPException(404, "Team not found")

            row = await conn.fetchrow("""
                UPDATE teams
                SET routing_policy = $2,
                    status = $3,
                    budget_inr = $4,
                    token_budget = $5,
                    rpm_limit = $6,
                    blocked_topics = $7,
                    cache_enabled = $8,
                    cache_threshold = $9,
                    cache_ttl = $10,
                    pii_redaction = TRUE,
                    updated_at = NOW()
                WHERE id = $1
                RETURNING id, name, status, routing_policy
            """,
                team_id,
                body.routing_policy,
                body.status,
                body.budget_inr,
                body.token_budget,
                body.rpm_limit,
                body.blocked_topics,
                body.cache_enabled,
                body.cache_threshold,
                body.cache_ttl,
            )

            changed = any([
                previous["routing_policy"] != body.routing_policy,
                previous["blocked_topics"] != body.blocked_topics,
                previous["cache_enabled"] != body.cache_enabled,
                previous["cache_threshold"] != body.cache_threshold,
                previous["cache_ttl"] != body.cache_ttl,
            ])

            if changed:
                await conn.execute("""
                    DELETE FROM semantic_cache
                    WHERE team_id = $1
                """, team_id)

    return dict(row)


@router.post("/teams/{team_id}/keys")
async def create_team_key(
    team_id: UUID,
    body: KeyCreate,
    request: Request,
):

    db = request.app.state.db

    exists = await db.fetchval(
        "SELECT EXISTS(SELECT 1 FROM teams WHERE id=$1)",
        team_id,
    )

    if not exists:
        raise HTTPException(404, "Team not found")

    key = generate_api_key()

    row = await db.fetchrow("""
        INSERT INTO api_keys(
            team_id, name, key_hash, key_prefix
        )
        VALUES($1, $2, $3, $4)
        RETURNING id, name, key_prefix
    """,
        team_id,
        body.name.strip(),
        hash_api_key(key),
        key[:12],
    )

    return {
        **dict(row),
        "api_key": key,
    }


@router.post("/teams/{team_id}/keys/{key_id}/revoke")
async def revoke_team_key(
    team_id: UUID,
    key_id: UUID,
    request: Request,
):

    result = await request.app.state.db.execute("""
        UPDATE api_keys
        SET active = FALSE
        WHERE id = $1 AND team_id = $2
    """, key_id, team_id)

    if result == "UPDATE 0":
        raise HTTPException(404, "API key not found")

    return {"revoked": True}