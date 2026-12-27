from uuid import UUID

from fastapi import (
    APIRouter, Depends, HTTPException, Request
)
from pydantic import BaseModel, Field

from backend.authentication.security import require_admin
from backend.guardrails.policy import sanitize
from backend.prompts.service import variable_names

router = APIRouter(
    prefix="/api",
    tags=["Prompt Registry"],
    dependencies=[Depends(require_admin)],
)


class PromptCreate(BaseModel):

    team_id: UUID
    name: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=2000)


class VersionCreate(BaseModel):

    system_prompt: str = Field(default="", max_length=20000)
    user_prompt: str = Field(min_length=1, max_length=20000)

    temperature: float = Field(default=0, ge=0, le=2)

    max_tokens: int = Field(default=1024, ge=1, le=8192)


def require_clean(value):

    _, count = sanitize(value)

    if count:
        raise HTTPException(
            400,
            "Sensitive information is not permitted",
        )


@router.get("/prompts")
async def list_prompts(
    request: Request,
    team_id: UUID | None = None,
):

    rows = await request.app.state.db.fetch(
        """
        SELECT p.*,
               (
                   SELECT MAX(version)
                   FROM prompt_versions
                   WHERE prompt_id = p.id
               ) AS latest_version,
               (
                   SELECT version
                   FROM prompt_versions
                   WHERE prompt_id = p.id
                     AND status = 'production'
               ) AS production_version
        FROM prompts p
        WHERE ($1::uuid IS NULL OR p.team_id = $1)
        ORDER BY p.created_at DESC
        """,
        team_id,
    )

    return [dict(row) for row in rows]


@router.post("/prompts", status_code=201)
async def create_prompt(body: PromptCreate, request: Request):

    require_clean(body.model_dump(mode="json"))

    row = await request.app.state.db.fetchrow(
        """
        INSERT INTO prompts(team_id, name, description)
        SELECT id, $2, $3
        FROM teams
        WHERE id = $1
        ON CONFLICT(team_id, name) DO NOTHING
        RETURNING *
        """,
        body.team_id,
        body.name,
        body.description,
    )

    if row is None:
        raise HTTPException(
            409,
            "Team not found or prompt name already exists",
        )

    return dict(row)


@router.get("/prompts/{prompt_id}/versions")
async def list_versions(prompt_id: UUID, request: Request):

    rows = await request.app.state.db.fetch(
        """
        SELECT *
        FROM prompt_versions
        WHERE prompt_id = $1
        ORDER BY version DESC
        """,
        prompt_id,
    )

    return [dict(row) for row in rows]


@router.post(
    "/prompts/{prompt_id}/versions",
    status_code=201,
)
async def create_version(
    prompt_id: UUID,
    body: VersionCreate,
    request: Request,
):

    require_clean(body.model_dump())

    db = request.app.state.db

    async with db.acquire() as conn:
        async with conn.transaction():

            prompt = await conn.fetchrow(
                "SELECT id FROM prompts WHERE id=$1 FOR UPDATE",
                prompt_id,
            )

            if prompt is None:
                raise HTTPException(404, "Prompt not found")

            number = await conn.fetchval(
                """
                SELECT COALESCE(MAX(version), 0) + 1
                FROM prompt_versions
                WHERE prompt_id=$1
                """,
                prompt_id,
            )

            variables = {
                name: None
                for name in variable_names(
                    body.system_prompt,
                    body.user_prompt,
                )
            }

            row = await conn.fetchrow(
                """
                INSERT INTO prompt_versions(
                    prompt_id,
                    version,
                    system_prompt,
                    user_prompt,
                    variables,
                    configuration,
                    status
                )
                VALUES($1,$2,$3,$4,$5,$6,'draft')
                RETURNING *
                """,
                prompt_id,
                number,
                body.system_prompt,
                body.user_prompt,
                variables,
                {
                    "temperature": body.temperature,
                    "max_tokens": body.max_tokens,
                },
            )

    return dict(row)


@router.post(
    "/prompts/{prompt_id}/versions/{version}/promote"
)
async def promote_version(
    prompt_id: UUID,
    version: int,
    request: Request,
):

    db = request.app.state.db

    async with db.acquire() as conn:
        async with conn.transaction():

            await conn.fetchrow(
                "SELECT id FROM prompts WHERE id=$1 FOR UPDATE",
                prompt_id,
            )

            target = await conn.fetchrow(
                """
                SELECT id FROM prompt_versions
                WHERE prompt_id=$1 AND version=$2
                """,
                prompt_id,
                version,
            )

            if target is None:
                raise HTTPException(404, "Version not found")

            await conn.execute(
                """
                UPDATE prompt_versions
                SET status='archived'
                WHERE prompt_id=$1
                  AND status='production'
                """,
                prompt_id,
            )

            promoted = await conn.fetchrow(
                """
                UPDATE prompt_versions
                SET status='production'
                WHERE id=$1
                RETURNING *
                """,
                target["id"],
            )

    return dict(promoted)