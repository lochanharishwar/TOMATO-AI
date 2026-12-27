import uuid

from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from backend.authentication.security import (
    generate_api_key,
    hash_api_key,
    require_admin,
)
from backend.core.config import get_settings

router = APIRouter(prefix="/api", tags=["Teams"])


class TeamCreate(BaseModel):
    name: str = Field(default="Evaluation Team", min_length=1, max_length=120)
    rpm: int | None = Field(default=None, ge=1, le=10000)
    budget_inr: Decimal | None = Field(default=None, ge=0, le=1000000)
    token_budget: int | None = Field(default=None, ge=0)
    blocked_topics: list[str] = Field(default_factory=list, max_length=100)

    routing_policy: Literal[
        "cheapest", "fastest", "quality"
    ] = "cheapest"


async def create_team_with_key(request: Request, body: TeamCreate):
    settings = get_settings()

    slug = "team-" + uuid.uuid4().hex[:12]
    api_key = generate_api_key()

    rpm = body.rpm if body.rpm is not None else settings.default_rpm

    budget = (
        body.budget_inr
        if body.budget_inr is not None
        else Decimal(str(settings.default_budget_inr))
    )

    token_budget = (
        body.token_budget
        if body.token_budget is not None
        else settings.default_token_budget
    )

    async with request.app.state.db.acquire() as conn:
        async with conn.transaction():
            team = await conn.fetchrow(
                """
                INSERT INTO teams (
                    name, slug, rpm_limit, budget_inr,
                    token_budget, blocked_topics, routing_policy
                )
                VALUES ($1, $2, $3, $4, $5, $6, $7)
                RETURNING id, name, slug
                """,
                body.name,
                slug,
                rpm,
                budget,
                token_budget,
                body.blocked_topics,
                body.routing_policy,
            )

            await conn.execute(
                """
                INSERT INTO api_keys (
                    team_id, name, key_hash, key_prefix
                )
                VALUES ($1, $2, $3, $4)
                """,
                team["id"],
                "Default key",
                hash_api_key(api_key),
                api_key[:12],
            )

    return {
        "team_id": str(team["id"]),
        "name": team["name"],
        "api_key": api_key,
    }


@router.post("/teams")
async def create_team(
    body: TeamCreate,
    request: Request,
    admin=Depends(require_admin),
):
    return await create_team_with_key(request, body)


@router.get("/teams")
async def list_teams(request: Request, admin=Depends(require_admin)):
    rows = await request.app.state.db.fetch(
        """
        SELECT id, name, slug, status, routing_policy,
               rpm_limit, budget_inr, spent_inr,
               token_budget, tokens_used, created_at
        FROM teams
        ORDER BY created_at DESC
        """
    )

    return [dict(row) for row in rows]


@router.post("/eval/team")
async def create_evaluation_team(
    request: Request,
    body: TeamCreate | None = None,
):
    if not get_settings().enable_eval_hooks:
        raise HTTPException(404, "Not found")

    result = await create_team_with_key(
        request,
        body or TeamCreate(),
    )

    return {"api_key": result["api_key"]}


@router.get("/eval/providers")
async def evaluation_providers(request: Request):
    if not get_settings().enable_eval_hooks:
        raise HTTPException(404, "Not found")

    rows = await request.app.state.db.fetch(
        """
        SELECT name FROM providers
        WHERE enabled = TRUE AND model IS NOT NULL
        ORDER BY priority
        """
    )

    return {"providers": [row["name"] for row in rows]}