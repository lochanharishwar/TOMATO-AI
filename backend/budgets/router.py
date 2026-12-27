from uuid import UUID
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from backend.authentication.security import require_admin

router = APIRouter(prefix="/api", tags=["Budgets"])


class BudgetUpdate(BaseModel):
    budget_inr: Decimal = Field(ge=0, le=1000000)
    token_budget: int = Field(ge=0)
    rpm_limit: int = Field(ge=1, le=10000)


@router.get("/budgets")
async def budgets(
    request: Request,
    admin=Depends(require_admin),
):
    rows = await request.app.state.db.fetch(
        """
        SELECT id, name,
               budget_inr, spent_inr, reserved_inr,
               GREATEST(
                   budget_inr - spent_inr - reserved_inr,
                   0
               ) AS available_inr,
               token_budget, tokens_used, reserved_tokens,
               GREATEST(
                   token_budget - tokens_used - reserved_tokens,
                   0
               ) AS available_tokens,
               rpm_limit
        FROM teams
        ORDER BY name
        """
    )

    return [dict(row) for row in rows]


@router.patch("/teams/{team_id}/budget")
async def update_budget(
    team_id: UUID,
    body: BudgetUpdate,
    request: Request,
    admin=Depends(require_admin),
):
    row = await request.app.state.db.fetchrow(
        """
        UPDATE teams
        SET budget_inr = $2,
            token_budget = $3,
            rpm_limit = $4,
            updated_at = NOW()
        WHERE id = $1
        RETURNING id, budget_inr, token_budget, rpm_limit
        """,
        team_id,
        body.budget_inr,
        body.token_budget,
        body.rpm_limit,
    )

    if row is None:
        raise HTTPException(404, "Team not found")

    return dict(row)


@router.get("/usage")
async def usage(
    request: Request,
    team_id: UUID | None = None,
    admin=Depends(require_admin),
):
    rows = await request.app.state.db.fetch(
        """
        SELECT id, request_id, team_id, provider, model,
               reserved_tokens, reserved_inr,
               input_tokens, output_tokens, total_tokens,
               cost_inr, status, reason, created_at
        FROM usage_ledger
        WHERE ($1::uuid IS NULL OR team_id = $1)
        ORDER BY created_at DESC
        LIMIT 200
        """,
        team_id,
    )

    return [dict(row) for row in rows]