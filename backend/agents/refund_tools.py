from uuid import uuid4

from fastapi.encoders import jsonable_encoder

from backend.agents.refund_policy import evaluate_eligibility
from backend.guardrails.policy import redact_text

MOCK_REFUND_STATUS = 'completed'


def tool_definition(name, description, properties, required):

    return {
        "type":"function",
        "function":{
            "name":name,
            "description":description,
            "parameters":{
                "type":"object",
                "properties":properties,
                "required":required,
                "additionalProperties":False,
            },
        },
    }


ORDER_ID = {
    "type":"string",
    "description":"Order ID selected for this session",
}


TOOLS = [

    tool_definition(
        "get_order",
        "Retrieve the selected order from the orders database.",
        {"order_id":ORDER_ID},
        ["order_id"],
    ),

    tool_definition(
        "check_refund_eligibility",
        "Check the actual refund rules and eligible amount.",
        {"order_id":ORDER_ID},
        ["order_id"],
    ),

    tool_definition(
        "issue_refund",
        "Create a simulated refund only when explicitly confirmed.",
        {
            "order_id":ORDER_ID,
            "reason":{
                "type":"string",
                "description":"Short reason for the refund",
            },
        },
        ["order_id","reason"],
    ),
]


async def get_order(db, order_id):

    row = await db.fetchrow(
        """
        SELECT id AS order_id,
               product_name,
               amount_inr,
               status,
               payment_status,
               delivered_at,
               refundable
        FROM orders
        WHERE id=$1
        """,
        order_id,
    )

    return dict(row) if row else None


async def issue_refund(
    db,
    order_id,
    reason,
    confirmed,
    request_id,
):

    if not confirmed:

        return {
            "success":False,
            "code":"CONFIRMATION_REQUIRED",
            "message":"Explicit confirmation is required",
        }

    safe_reason,_ = redact_text(reason)

    async with db.acquire() as conn:

        async with conn.transaction():

            order = await conn.fetchrow(
                """
                SELECT *
                FROM orders
                WHERE id=$1
                FOR UPDATE
                """,
                order_id,
            )

            if order is None:

                return {
                    "success":False,
                    "code":"ORDER_NOT_FOUND",
                }

            existing = await conn.fetchrow(
                """
                SELECT id,order_id,amount_inr,status
                FROM refunds
                WHERE order_id=$1
                """,
                order_id,
            )

            if existing:

                return {
                    "success":False,
                    "code":"ALREADY_REFUNDED",
                    "refund":jsonable_encoder(
                        dict(existing)
                    ),
                }

            eligibility = evaluate_eligibility(order)

            if not eligibility["eligible"]:

                return {
                    "success":False,
                    "code":"NOT_ELIGIBLE",
                    **eligibility,
                }

            refund = await conn.fetchrow(
                """
                INSERT INTO refunds(
                    order_id,
                    amount_inr,
                    reason,
                    request_id,
                    status
                )
                VALUES($1,$2,$3,$4,$5)
                ON CONFLICT(order_id) DO NOTHING
                RETURNING *
                """,
                order_id,
                order["amount_inr"],
                safe_reason[:1000],
                request_id or str(uuid4()),
                MOCK_REFUND_STATUS,
            )

            if refund is None:

                return {
                    "success":False,
                    "code":"ALREADY_REFUNDED",
                }

            await conn.execute(
                """
                UPDATE orders
                SET payment_status='refunded'
                WHERE id=$1
                """,
                order_id,
            )

            return {
                "success":True,
                "code":"MOCK_REFUND_ISSUED",
                "refund":jsonable_encoder(
                    dict(refund)
                ),
                "mock":True,
            }


async def execute_tool(
    db,
    name,
    arguments,
    session_order_id,
    confirmed,
    request_id=None,
):

    if not isinstance(arguments,dict):

        return {"success":False,"code":"INVALID_ARGUMENTS"}

    order_id = arguments.get("order_id")

    if order_id != session_order_id:

        return {
            "success":False,
            "code":"ORDER_SCOPE_VIOLATION",
            "message":"Tool is restricted to the selected order",
        }

    if name == "get_order":

        order = await get_order(db,order_id)

        return {
            "success":order is not None,
            "order":jsonable_encoder(order),
        }

    if name == "check_refund_eligibility":

        order = await get_order(db,order_id)

        return evaluate_eligibility(order)

    if name == "issue_refund":

        return await issue_refund(
            db,
            order_id,
            str(arguments.get("reason","Customer refund request")),
            confirmed,
            request_id,
        )

    return {
        "success":False,
        "code":"UNKNOWN_TOOL",
    }