import json

from decimal import Decimal, ROUND_UP

from fastapi import HTTPException

MILLION = Decimal("1000000")
PRECISION = Decimal("0.00000001")


def calculate_cost(input_tokens, output_tokens, input_rate, output_rate):
    amount = (
        Decimal(input_tokens) * Decimal(input_rate)
        + Decimal(output_tokens) * Decimal(output_rate)
    ) / MILLION

    return amount.quantize(PRECISION, rounding=ROUND_UP)


def estimate_input(messages, options):
    payload = json.dumps(
        {"messages": messages, "options": options},
        ensure_ascii=False,
    ).encode("utf-8")

    if len(payload) > 60000:
        raise HTTPException(413, "Request exceeds gateway size limit")

    # Conservative estimate for text content and message framing.
    # Exact counts come from the provider after completion.
    return len(payload) + 128 + 32 * len(messages)


async def reserve_budget(
    db,
    team,
    request_id,
    route,
    messages,
    options,
):
    input_rate = route["input_cost_per_million_inr"]
    output_rate = route["output_cost_per_million_inr"]

    if input_rate is None or output_rate is None:
        raise HTTPException(503, "Model pricing is not configured")

    input_estimate = estimate_input(messages, options)
    output_maximum = int(options.get("max_tokens", 512))

    reserved_tokens = input_estimate + output_maximum

    reserved_inr = calculate_cost(
        input_estimate,
        output_maximum,
        input_rate,
        output_rate,
    )

    async with db.acquire() as conn:
        async with conn.transaction():

            row = await conn.fetchrow(
                """
                UPDATE teams
                SET reserved_tokens =
                        reserved_tokens + $2,
                    reserved_inr =
                        reserved_inr + $3,
                    updated_at = NOW()

                WHERE id = $1
                  AND status = 'active'

                  AND tokens_used
                      + reserved_tokens
                      + $2 <= token_budget

                  AND spent_inr
                      + reserved_inr
                      + $3 <= budget_inr

                RETURNING id
                """,
                team["id"],
                reserved_tokens,
                reserved_inr,
            )

            if row is None:
                raise HTTPException(
                    429,
                    "Team token or INR budget exceeded",
                )

            reservation = await conn.fetchrow(
                """
                INSERT INTO usage_ledger (
                    request_id,
                    team_id,
                    api_key_id,
                    provider,
                    model,
                    reserved_tokens,
                    reserved_inr,
                    input_rate,
                    output_rate
                )
                VALUES (
                    $1, $2, $3, $4, $5,
                    $6, $7, $8, $9
                )
                RETURNING *
                """,
                request_id,
                team["id"],
                team.get("api_key_id"),
                route["name"],
                route["model"],
                reserved_tokens,
                reserved_inr,
                input_rate,
                output_rate,
            )

    return dict(reservation)


def normalize_usage(usage):
    if not isinstance(usage, dict):
        return None

    required = (
        "prompt_tokens",
        "completion_tokens",
        "total_tokens",
    )

    for name in required:
        value = usage.get(name)

        if (
            not isinstance(value, int)
            or isinstance(value, bool)
            or value < 0
        ):
            return None

    return {
        "input_tokens": usage["prompt_tokens"],
        "output_tokens": usage["completion_tokens"],
        "total_tokens": usage["total_tokens"],
    }


async def finish_reservation(
    db,
    reservation,
    usage=None,
    release=False,
    reason=None,
):
    normalized = normalize_usage(usage)

    async with db.acquire() as conn:
        async with conn.transaction():

            row = await conn.fetchrow(
                """
                SELECT *
                FROM usage_ledger
                WHERE id = $1
                FOR UPDATE
                """,
                reservation["id"],
            )

            if row is None:
                raise RuntimeError("Usage reservation missing")

            if row["status"] != "reserved":
                return {
                    "status": row["status"],
                    "total_tokens": row["total_tokens"],
                    "cost_inr": row["cost_inr"],
                }

            if normalized is not None:
                cost = calculate_cost(
                    normalized["input_tokens"],
                    normalized["output_tokens"],
                    row["input_rate"],
                    row["output_rate"],
                )

                await conn.execute(
                    """
                    UPDATE teams
                    SET reserved_tokens =
                            reserved_tokens - $2,
                        reserved_inr =
                            reserved_inr - $3,
                        tokens_used =
                            tokens_used + $4,
                        spent_inr =
                            spent_inr + $5,
                        updated_at = NOW()
                    WHERE id = $1
                    """,
                    row["team_id"],
                    row["reserved_tokens"],
                    row["reserved_inr"],
                    normalized["total_tokens"],
                    cost,
                )

                await conn.execute(
                    """
                    UPDATE usage_ledger
                    SET input_tokens = $2,
                        output_tokens = $3,
                        total_tokens = $4,
                        cost_inr = $5,
                        status = 'accounted',
                        completed_at = NOW()
                    WHERE id = $1
                    """,
                    row["id"],
                    normalized["input_tokens"],
                    normalized["output_tokens"],
                    normalized["total_tokens"],
                    cost,
                )

                return {
                    "status": "accounted",
                    **normalized,
                    "cost_inr": cost,
                }

            if release:
                await conn.execute(
                    """
                    UPDATE teams
                    SET reserved_tokens =
                            reserved_tokens - $2,
                        reserved_inr =
                            reserved_inr - $3,
                        updated_at = NOW()
                    WHERE id = $1
                    """,
                    row["team_id"],
                    row["reserved_tokens"],
                    row["reserved_inr"],
                )

                await conn.execute(
                    """
                    UPDATE usage_ledger
                    SET status = 'released',
                        reason = $2,
                        completed_at = NOW()
                    WHERE id = $1
                    """,
                    row["id"],
                    reason,
                )

                return {"status": "released"}

            # No reliable provider usage is available.
            # Keep the reservation held until reconciliation.
            await conn.execute(
                """
                UPDATE usage_ledger
                SET status = 'uncertain',
                    reason = $2,
                    completed_at = NOW()
                WHERE id = $1
                """,
                row["id"],
                reason or "Provider usage unavailable",
            )

            return {"status": "uncertain"}