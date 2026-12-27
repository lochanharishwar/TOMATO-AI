from datetime import datetime, timezone, timedelta


REFUND_WINDOW_DAYS = 7


def evaluate_eligibility(order, now=None):

    if order is None:

        return {
            "eligible":False,
            "reason":"Order not found",
        }

    if order["payment_status"] == "refunded":

        return {
            "eligible":False,
            "reason":"Order has already been refunded",
        }

    if order["payment_status"] != "paid":

        return {
            "eligible":False,
            "reason":"Order has not been paid",
        }

    if order["status"] != "delivered":

        return {
            "eligible":False,
            "reason":"Order has not been delivered",
        }

    if not order["refundable"]:

        return {
            "eligible":False,
            "reason":"Order is marked non-refundable",
        }

    delivered = order["delivered_at"]

    if delivered is None:

        return {
            "eligible":False,
            "reason":"Delivery date unavailable",
        }

    now = now or datetime.now(timezone.utc)

    if delivered.tzinfo is None:

        delivered = delivered.replace(
            tzinfo=timezone.utc
        )

    if delivered > now:

        return {
            "eligible":False,
            "reason":"Invalid delivery date",
        }

    if now-delivered > timedelta(
        days=REFUND_WINDOW_DAYS
    ):

        return {
            "eligible":False,
            "reason":"Seven-day refund window expired",
        }

    return {
        "eligible":True,
        "reason":"Order satisfies refund policy",
        "amount_inr":float(order["amount_inr"]),
    }