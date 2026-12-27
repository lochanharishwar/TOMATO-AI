from uuid import UUID, uuid4

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Request,
)

from pydantic import BaseModel, Field

from backend.authentication.security import require_admin
from backend.agents.refund_agent import run_agent
from backend.guardrails.policy import sanitize

router = APIRouter(
    prefix="/api/agent",
    tags=["Refund Agent"],
    dependencies=[Depends(require_admin)],
)


class SessionCreate(BaseModel):

    team_id: UUID
    order_id: str = Field(min_length=1,max_length=100)


class ChatMessage(BaseModel):

    message: str = Field(min_length=1,max_length=4000)
    model: str = Field(default="auto",max_length=150)
    confirm_refund: bool = False


@router.get("/orders")
async def orders(request: Request):

    rows = await request.app.state.db.fetch(
        """
        SELECT id,
               product_name,
               amount_inr,
               status,
               payment_status,
               delivered_at,
               refundable
        FROM orders
        ORDER BY id
        LIMIT 200
        """
    )

    return [dict(row) for row in rows]


@router.get("/refunds")
async def refunds(request: Request):

    rows = await request.app.state.db.fetch(
        """
        SELECT *
        FROM refunds
        ORDER BY created_at DESC
        LIMIT 100
        """
    )

    return [dict(row) for row in rows]


@router.post("/sessions",status_code=201)
async def create_session(
    body: SessionCreate,
    request: Request,
):

    db = request.app.state.db

    row = await db.fetchrow(
        """
        INSERT INTO agent_sessions(
            team_id,order_id,messages
        )
        SELECT t.id,o.id,'[]'::jsonb
        FROM teams t
        CROSS JOIN orders o
        WHERE t.id=$1 AND o.id=$2
        RETURNING *
        """,
        body.team_id,
        body.order_id,
    )

    if row is None:

        raise HTTPException(
            404,
            "Team or order not found",
        )

    return dict(row)


@router.get("/sessions")
async def sessions(
    request: Request,
    team_id: UUID | None = None,
):

    rows = await request.app.state.db.fetch(
        """
        SELECT *
        FROM agent_sessions
        WHERE ($1::uuid IS NULL OR team_id=$1)
        ORDER BY updated_at DESC
        LIMIT 100
        """,
        team_id,
    )

    return [dict(row) for row in rows]


@router.get("/sessions/{session_id}")
async def session_detail(
    session_id: UUID,
    request: Request,
):

    row = await request.app.state.db.fetchrow(
        "SELECT * FROM agent_sessions WHERE id=$1",
        session_id,
    )

    if row is None:

        raise HTTPException(404,"Session not found")

    return dict(row)


@router.post("/sessions/{session_id}/chat")
async def chat(
    session_id: UUID,
    body: ChatMessage,
    request: Request,
):

    db = request.app.state.db

    token = uuid4().hex

    session = await db.fetchrow(
        """
        UPDATE agent_sessions
        SET busy_token=$2,
            busy_until=NOW()+INTERVAL '20 minutes'
        WHERE id=$1
          AND (
              busy_until IS NULL
              OR busy_until < NOW()
          )
        RETURNING *
        """,
        session_id,
        token,
    )

    if session is None:

        exists = await db.fetchval(
            "SELECT EXISTS(SELECT 1 FROM agent_sessions WHERE id=$1)",
            session_id,
        )

        raise HTTPException(
            409 if exists else 404,
            "Session busy" if exists else "Session not found",
        )

    try:

        message,_ = sanitize(body.message)

        history = list(session["messages"] or [])

        history.append({
            "role":"user",
            "content":message,
        })

        result = await run_agent(
            request.app,
            session["team_id"],
            session["order_id"],
            history,
            model=body.model,
            confirmed=body.confirm_refund,
        )

        history.append({
            "role":"assistant",
            "content":result["reply"],
        })

        await db.execute(
            """
            UPDATE agent_sessions
            SET messages=$3,
                tool_events=tool_events||$4::jsonb,
                trace_ids=trace_ids||$5::jsonb,
                updated_at=NOW()
            WHERE id=$1 AND busy_token=$2
            """,
            session_id,
            token,
            history,
            result["tool_events"],
            result["trace_ids"],
        )

        return {
            "session_id":str(session_id),
            **result,
        }

    finally:

        await db.execute(
            """
            UPDATE agent_sessions
            SET busy_token=NULL,busy_until=NULL
            WHERE id=$1 AND busy_token=$2
            """,
            session_id,
            token,
        )