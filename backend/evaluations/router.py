from uuid import UUID
from typing import Any

from fastapi import (
    APIRouter, Depends, HTTPException, Request
)

from pydantic import BaseModel, Field

from backend.authentication.security import require_admin
from backend.prompts.router import require_clean

router = APIRouter(
    prefix="/api",
    tags=["Evaluations"],
    dependencies=[Depends(require_admin)],
)


class DatasetCreate(BaseModel):

    team_id: UUID
    name: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=2000)


class ItemCreate(BaseModel):

    input: dict
    expected_output: Any


class RunCreate(BaseModel):

    dataset_id: UUID

    prompt_version_ids: list[UUID] = Field(
        min_length=2,
        max_length=2,
    )


@router.get("/datasets")
async def datasets(request: Request):

    rows = await request.app.state.db.fetch(
        """
        SELECT d.*,
           (
               SELECT COUNT(*)
               FROM dataset_items
               WHERE dataset_id=d.id
           ) AS item_count
        FROM datasets d
        ORDER BY d.created_at DESC
        """
    )

    return [dict(row) for row in rows]


@router.post("/datasets", status_code=201)
async def create_dataset(
    body: DatasetCreate,
    request: Request,
):

    require_clean(body.model_dump(mode="json"))

    row = await request.app.state.db.fetchrow(
        """
        INSERT INTO datasets(team_id,name,description)
        SELECT id,$2,$3 FROM teams WHERE id=$1
        RETURNING *
        """,
        body.team_id,
        body.name,
        body.description,
    )

    if row is None:
        raise HTTPException(404, "Team not found")

    return dict(row)


@router.get("/datasets/{dataset_id}/items")
async def dataset_items(
    dataset_id: UUID,
    request: Request,
):

    rows = await request.app.state.db.fetch(
        """
        SELECT * FROM dataset_items
        WHERE dataset_id=$1
        ORDER BY id
        """,
        dataset_id,
    )

    return [dict(row) for row in rows]


@router.post(
    "/datasets/{dataset_id}/items",
    status_code=201,
)
async def create_item(
    dataset_id: UUID,
    body: ItemCreate,
    request: Request,
):

    require_clean(body.model_dump())

    row = await request.app.state.db.fetchrow(
        """
        INSERT INTO dataset_items(
            dataset_id,input,expected_output
        )
        SELECT id,$2,$3
        FROM datasets
        WHERE id=$1
        RETURNING *
        """,
        dataset_id,
        body.input,
        body.expected_output,
    )

    if row is None:
        raise HTTPException(404, "Dataset not found")

    return dict(row)


@router.post("/evals/runs", status_code=202)
async def create_run(body: RunCreate, request: Request):

    db = request.app.state.db

    dataset = await db.fetchrow(
        "SELECT * FROM datasets WHERE id=$1",
        body.dataset_id,
    )

    if dataset is None:
        raise HTTPException(404, "Dataset not found")

    versions = await db.fetch(
        """
        SELECT v.id, v.prompt_id, v.version
        FROM prompt_versions v
        JOIN prompts p ON p.id=v.prompt_id
        WHERE v.id=ANY($1::uuid[])
          AND p.team_id=$2
        """,
        body.prompt_version_ids,
        dataset["team_id"],
    )

    if (
        len(versions) != 2
        or len({v["prompt_id"] for v in versions}) != 1
    ):
        raise HTTPException(
            400,
            "Select two versions of one team-owned prompt",
        )

    items = await db.fetch(
        """
        SELECT id FROM dataset_items
        WHERE dataset_id=$1
        ORDER BY id
        LIMIT 21
        """,
        body.dataset_id,
    )

    if not 1 <= len(items) <= 20:
        raise HTTPException(
            400,
            "Dataset must contain 1 to 20 items",
        )

    providers = await db.fetch(
        """
        SELECT name,model
        FROM providers
        WHERE enabled=TRUE
          AND name IN ('gemini','groq')
        ORDER BY name
        """
    )

    if len(providers) != 2:
        raise HTTPException(
            503,
            "Two enabled providers are required",
        )

    config = {
        "version_ids": [
            str(v["id"]) for v in versions
        ],
        "item_ids": [
            str(item["id"]) for item in items
        ],
        "routes": [
            dict(provider) for provider in providers
        ],
        "total_cases": len(items) * 4,
    }

    run = await db.fetchrow(
        """
        INSERT INTO evaluation_runs(
            team_id,dataset_id,status,configuration
        )
        VALUES($1,$2,'queued',$3)
        RETURNING *
        """,
        dataset["team_id"],
        dataset["id"],
        config,
    )

    return dict(run)


@router.get("/evals/runs")
async def list_runs(request: Request):

    rows = await request.app.state.db.fetch(
        """
        SELECT * FROM evaluation_runs
        ORDER BY created_at DESC
        LIMIT 100
        """
    )

    return [dict(row) for row in rows]


@router.get("/evals/runs/{run_id}")
async def run_detail(run_id: UUID, request: Request):

    db = request.app.state.db

    run = await db.fetchrow(
        "SELECT * FROM evaluation_runs WHERE id=$1",
        run_id,
    )

    if run is None:
        raise HTTPException(404, "Run not found")

    results = await db.fetch(
        """
        SELECT r.*,v.version
        FROM evaluation_results r
        JOIN prompt_versions v
          ON v.id=r.prompt_version_id
        WHERE r.run_id=$1
        ORDER BY v.version,r.requested_model,r.id
        """,
        run_id,
    )

    return {
        **dict(run),
        "completed_cases": len(results),
        "results": [dict(row) for row in results],
    }