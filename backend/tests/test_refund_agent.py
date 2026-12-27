from datetime import datetime,timezone,timedelta
from unittest.mock import AsyncMock

import pytest

from backend.agents.refund_policy import (
    evaluate_eligibility,
)

from backend.agents.refund_tools import (
    issue_refund,
    execute_tool,
)


def order(**changes):

    return {
        "status":"delivered",
        "payment_status":"paid",
        "refundable":True,
        "delivered_at":datetime.now(
            timezone.utc
        )-timedelta(days=2),
        "amount_inr":2499,
        **changes,
    }


def test_eligible_order():

    assert evaluate_eligibility(order())["eligible"]


def test_expired_order():

    value = order(
        delivered_at=datetime.now(
            timezone.utc
        )-timedelta(days=10)
    )

    assert not evaluate_eligibility(value)["eligible"]


def test_refunded_order():

    assert not evaluate_eligibility(
        order(payment_status="refunded")
    )["eligible"]


def test_undelivered_order():

    assert not evaluate_eligibility(
        order(status="processing")
    )["eligible"]


def test_non_refundable_order():

    assert not evaluate_eligibility(
        order(refundable=False)
    )["eligible"]


@pytest.mark.asyncio
async def test_refund_requires_confirmation():

    db = AsyncMock()

    result = await issue_refund(
        db,
        "ORD-1001",
        "Test",
        False,
        "test-request",
    )

    assert result["code"] == "CONFIRMATION_REQUIRED"

    db.acquire.assert_not_called()


@pytest.mark.asyncio
async def test_tool_order_scope():

    db = AsyncMock()

    result = await execute_tool(
        db,
        "get_order",
        {"order_id":"ORD-1002"},
        "ORD-1001",
        False,
    )

    assert result["code"] == "ORDER_SCOPE_VIOLATION"

    db.fetchrow.assert_not_called()