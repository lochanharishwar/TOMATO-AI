import asyncio
import re

from pathlib import Path
from uuid import UUID

from backend.database.connection import create_database_pool

ROOT = Path(__file__).resolve().parents[1]


async def inspect_database():

    pool = await create_database_pool()

    try:

        columns = await pool.fetch(
            """
            SELECT column_name,is_nullable,column_default
            FROM information_schema.columns
            WHERE table_schema='public'
              AND table_name='refunds'
            ORDER BY ordinal_position
            """
        )

        print("\nRefunds table schema:")

        for column in columns:

            print(
                column["column_name"],
                "| Nullable:",
                column["is_nullable"],
                "| Has default:",
                column["column_default"] is not None,
            )

        # Read the existing mock completed-refund status
        # rather than guessing the database's accepted value.

        status = await pool.fetchval(
            """
            SELECT r.status
            FROM refunds r
            JOIN orders o ON o.id=r.order_id
            WHERE o.payment_status='refunded'
            LIMIT 1
            """
        )

        if status is None:

            raise RuntimeError(
                "No existing mock refund status found"
            )

        status = str(status)

        if not re.fullmatch(
            r"[A-Za-z0-9_ -]{1,50}",
            status,
        ):

            raise RuntimeError("Unexpected refund status")

        print("\nVerified mock refund status:",status)

        supplied = {
            "order_id",
            "amount_inr",
            "reason",
            "request_id",
            "status",
        }

        missing = [
            column["column_name"]
            for column in columns
            if column["is_nullable"] == "NO"
            and column["column_default"] is None
            and column["column_name"] not in supplied
        ]

        if missing:

            raise RuntimeError(
                "Additional mandatory fields: "
                + ", ".join(missing)
            )

        return status

    finally:

        await pool.close()


def patch_refund_tools(status):

    path = ROOT / "backend/agents/refund_tools.py"

    source = path.read_text(encoding="utf-8")

    if "MOCK_REFUND_STATUS =" not in source:

        marker = (
            "from backend.guardrails.policy import redact_text"
        )

        source = source.replace(
            marker,
            marker
            + "\n\nMOCK_REFUND_STATUS = "
            + repr(status),
            1,
        )

    else:

        source = re.sub(
            r"^MOCK_REFUND_STATUS = .*$",
            "MOCK_REFUND_STATUS = " + repr(status),
            source,
            flags=re.MULTILINE,
        )

    old = """                INSERT INTO refunds(
                    order_id,
                    amount_inr,
                    reason,
                    request_id
                )
                VALUES($1,$2,$3,$4)"""

    new = """                INSERT INTO refunds(
                    order_id,
                    amount_inr,
                    reason,
                    request_id,
                    status
                )
                VALUES($1,$2,$3,$4,$5)"""

    if old in source:

        source = source.replace(old,new,1)

        marker = """                request_id or str(uuid4()),"""

        if marker not in source:

            raise RuntimeError("Refund parameter marker missing")

        source = source.replace(
            marker,
            marker + "\n                MOCK_REFUND_STATUS,",
            1,
        )

    elif new not in source:

        raise RuntimeError("Refund SQL statement not found")

    path.write_text(source,encoding="utf-8")

    print("Refund insertion now supplies explicit status.")


def patch_error_diagnostics():

    path = ROOT / "backend/agents/refund_agent.py"

    source = path.read_text(encoding="utf-8")

    marker = "        error = type(exc).__name__"

    replacement = """        error = type(exc).__name__

        column = getattr(exc,"column_name",None)

        if column:
            error += f" (column: {column})"
"""

    if 'column = getattr(exc,"column_name",None)' not in source:

        if marker not in source:

            raise RuntimeError("Agent exception handler not found")

        source = source.replace(
            marker,
            replacement,
            1,
        )

    path.write_text(source,encoding="utf-8")

    print("Safe database error diagnostics installed.")


def patch_test_cleanup():

    path = ROOT / "scripts/verify_refund_agent.py"

    source = path.read_text(encoding="utf-8")

    start = source.index(
        "async def cleanup(team_id,order_id):"
    )

    end = source.index("def main():",start)

    replacement = '''
async def cleanup(team_id,order_id):

    pool = await create_database_pool()

    try:

        async with pool.acquire() as conn:

            async with conn.transaction():

                if team_id:

                    await conn.execute(
                        """
                        DELETE FROM agent_sessions
                        WHERE team_id=$1
                          AND order_id=$2
                        """,
                        UUID(team_id),
                        order_id,
                    )

                    await conn.execute(
                        "DELETE FROM teams WHERE id=$1",
                        UUID(team_id),
                    )

                await conn.execute(
                    "DELETE FROM refunds WHERE order_id=$1",
                    order_id,
                )

                await conn.execute(
                    "DELETE FROM orders WHERE id=$1",
                    order_id,
                )

    finally:

        await pool.close()


'''

    source = (
        source[:start]
        + replacement.lstrip()
        + source[end:]
    )

    path.write_text(source,encoding="utf-8")

    print("Foreign-key-safe verification cleanup installed.")


async def remove_previous_failed_test():

    # Exact temporary identifiers from the failed test.
    team_id = UUID(
        "22ce27cc-a67b-493f-bb83-11b260e93a4d"
    )

    order_id = "ORD-TEST-9a90d52a"

    pool = await create_database_pool()

    try:

        async with pool.acquire() as conn:

            async with conn.transaction():

                team = await conn.fetchrow(
                    """
                    SELECT id
                    FROM teams
                    WHERE id=$1
                      AND name='Refund Agent Verification'
                    """,
                    team_id,
                )

                order = await conn.fetchrow(
                    """
                    SELECT id
                    FROM orders
                    WHERE id=$1
                      AND customer_name='Test Customer'
                      AND product_name='Test Headphones'
                    """,
                    order_id,
                )

                if team:

                    await conn.execute(
                        """
                        DELETE FROM agent_sessions
                        WHERE team_id=$1
                          AND order_id=$2
                        """,
                        team_id,
                        order_id,
                    )

                    await conn.execute(
                        "DELETE FROM teams WHERE id=$1",
                        team_id,
                    )

                if order:

                    await conn.execute(
                        "DELETE FROM refunds WHERE order_id=$1",
                        order_id,
                    )

                    await conn.execute(
                        "DELETE FROM orders WHERE id=$1",
                        order_id,
                    )

        print("Previous failed test artifacts cleaned.")

    finally:

        await pool.close()


async def main():

    status = await inspect_database()

    patch_refund_tools(status)

    patch_error_diagnostics()

    patch_test_cleanup()

    await remove_previous_failed_test()


if __name__ == "__main__":

    asyncio.run(main())