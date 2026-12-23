import math
from datetime import datetime, timedelta, timezone

from pymongo.collection import Collection

PAGE_SIZE = 15
MAX_TRACKING_LENGTH = 60
IST = timezone(timedelta(hours=5, minutes=30))

# Razorpay's method names, written the way the admin reads them
PAYMENT_METHODS = {
    "upi": "UPI",
    "card": "Card",
    "netbanking": "Netbanking",
    "wallet": "Wallet",
}

# An order only moves forward: the key is the current status, the value is what comes after it
NEXT_STATUS = {
    "processing": "shipped",
    "shipped": "delivered",
}
CUSTOMER_MESSAGES = {
    "shipped": "Your order {order_id} ({title}) has been shipped.",
    "delivered": "Your order {order_id} ({title}) has been delivered.",
    "tracking": "The tracking details of your order {order_id} ({title}) have changed.",
    "cancel_rejected": "Your cancel request for order {order_id} ({title}) was not accepted. The order will be shipped.",
    "cancel_resolved": "Your issue with order {order_id} ({title}) has been resolved.",
    "cancelled": "Your order {order_id} ({title}) has been cancelled.",
}


def find_title(products: Collection, prod_id: str) -> str:
    product = products.find_one({"prod_id": prod_id}, {"title": 1})
    if product is None:
        return "Product"
    return product.get("title", "Product")


def format_paid_at(paid_at: int | None) -> str:
    if paid_at is None:
        return ""
    paid_time = datetime.fromtimestamp(paid_at, tz=IST)
    return paid_time.strftime("%d %b %Y, %I:%M %p IST")


def format_requested_at(requested_at: datetime | None) -> str:
    if requested_at is None:
        return ""
    # MongoDB returns UTC without saying so
    requested_time = requested_at.replace(tzinfo=timezone.utc).astimezone(IST)
    return requested_time.strftime("%d %b %Y, %I:%M %p IST")


def make_row(order: dict, products: Collection) -> dict:
    """Turn a saved order into the values shown on the orders page."""
    # Orders paid before shipping status existed have none saved
    status = order.get("shipping_status", "processing")
    method = order.get("payment_method") or ""
    next_status = NEXT_STATUS.get(status)
    if order.get("cancelled") == 1:
        status = "cancelled"
        next_status = None
    return {
        "order_id": order["order_id"],
        # The database id records when the order was made
        "date": order["_id"].generation_time.strftime("%d %b %Y"),
        "title": find_title(products, order.get("prod_id")),
        "price": order.get("price"),
        "address": order.get("address", ""),
        "status": status,
        "next_status": next_status,
        "courier_name": order.get("courier_name") or "",
        "tracking_number": order.get("tracking_number") or "",
        # A method missing from the list is shown as Razorpay names it
        "payment_method": PAYMENT_METHODS.get(method, method),
        "payment_id": order.get("payment_id") or "",
        "paid_at": format_paid_at(order.get("paid_at")),
        "cancel_requested_at": format_requested_at(order.get("cancel_requested_at")),
        "chat_id": order.get("chat_id") or "",
    }


def list_page(order_list: Collection, products: Collection, page: int) -> tuple[list, int, int, int]:
    """Return the paid orders of one page, the page number, the page count and the total."""
    # Cancelled paid orders stay listed, their payment id is needed for the refund
    query = {"payment_status": 1}
    total = order_list.count_documents(query)
    total_pages = max(1, math.ceil(total / PAGE_SIZE))
    # A page number from the address bar may be out of range
    page = min(max(page, 1), total_pages)

    skip = (page - 1) * PAGE_SIZE
    # Orders with a cancel request come first, so they are not missed on a later page
    newest_first = [("cancel_requested_at", -1), ("_id", -1)]
    found = order_list.find(query).sort(newest_first).skip(skip).limit(PAGE_SIZE)

    rows = []
    for order in found:
        rows.append(make_row(order, products))
    return rows, page, total_pages, total


def count_cancel_requests(order_list: Collection) -> int:
    query = {
        "payment_status": 1,
        "cancelled": {"$ne": 1},
        "cancel_requested_at": {"$ne": None},
        "shipping_status": {"$ne": "delivered"},
    }
    return order_list.count_documents(query)


def make_tracking_fields(courier_name: str, tracking_number: str) -> dict:
    # Both are optional. An empty box is saved as None, the same as never filled
    return {
        "courier_name": courier_name or None,
        "tracking_number": tracking_number or None,
    }


def change_status(
    order_list: Collection, order_id: str, new_status: str, courier_name: str, tracking_number: str
) -> dict | None:
    """Move a paid order to new_status. Return the updated order, or None if that move is not allowed.

    The courier and tracking number are only saved when the order becomes shipped.
    """
    old_status = None
    for current, following in NEXT_STATUS.items():
        if following == new_status:
            old_status = current

    if old_status is None:
        return None

    allowed_values = [old_status]
    if old_status == "processing":
        # None also matches orders that have no shipping_status field
        allowed_values.append(None)

    # Checking the old status in the same step stops a double click from notifying twice
    query = {
        "order_id": order_id,
        "payment_status": 1,
        "cancelled": {"$ne": 1},
        "shipping_status": {"$in": allowed_values},
    }
    changes = {"shipping_status": new_status}
    if new_status == "shipped":
        # An order with a cancel request waits until the request is rejected.
        # Checked here too, because an already open page still shows the button
        query["cancel_requested_at"] = None
        changes.update(make_tracking_fields(courier_name, tracking_number))

    order = order_list.find_one_and_update(query, {"$set": changes})
    if order is None:
        return None
    # The database hands back the order as it was before the change
    order.update(changes)
    return order


def change_tracking(
    order_list: Collection, order_id: str, courier_name: str, tracking_number: str
) -> dict | None:
    """Correct the details of a shipped order. Return the updated order, or None if nothing changed."""
    changes = make_tracking_fields(courier_name, tracking_number)

    # Matching only different values stops the customer getting the same message twice
    query = {
        "order_id": order_id,
        "payment_status": 1,
        "cancelled": {"$ne": 1},
        "shipping_status": "shipped",
        "$or": [
            {"courier_name": {"$ne": changes["courier_name"]}},
            {"tracking_number": {"$ne": changes["tracking_number"]}},
        ],
    }
    order = order_list.find_one_and_update(query, {"$set": changes})
    if order is None:
        return None
    order.update(changes)
    return order


def close_cancel_request(order_list: Collection, order_id: str, closed_field: str) -> dict | None:
    """Close a cancel request so the order can ship. Return the order, or None if there was no request.

    closed_field says how it ended: cancel_rejected_at or cancel_resolved_at.
    """
    query = {
        "order_id": order_id,
        "payment_status": 1,
        "cancelled": {"$ne": 1},
        "cancel_requested_at": {"$ne": None},
        "shipping_status": {"$in": ["processing", None]},
    }
    # The closing time is kept so there is a record that the customer had asked
    changes = {
        "$unset": {"cancel_requested_at": ""},
        "$set": {closed_field: datetime.now(timezone.utc)},
    }
    return order_list.find_one_and_update(query, changes)


def cancel_paid_order(order_list: Collection, order_id: str) -> dict | None:
    """Cancel an unshipped order that has a cancel request. The refund is done by hand in Razorpay."""
    query = {
        "order_id": order_id,
        "payment_status": 1,
        "cancelled": {"$ne": 1},
        "cancel_requested_at": {"$ne": None},
        "shipping_status": {"$in": ["processing", None]},
    }
    changes = {"$set": {"cancelled": 1, "cancelled_at": datetime.now(timezone.utc)}}
    return order_list.find_one_and_update(query, changes)


def make_customer_message(order: dict, products: Collection, event: str) -> str:
    """Write the message for a new status, or for "tracking" when only the details changed."""
    title = find_title(products, order.get("prod_id"))
    lines = [CUSTOMER_MESSAGES[event].format(order_id=order["order_id"], title=title)]

    if event not in ["delivered", "cancelled"]:
        courier_name = order.get("courier_name")
        tracking_number = order.get("tracking_number")
        if courier_name:
            lines.append(f"Courier: {courier_name}")
        if tracking_number:
            lines.append(f"Tracking number: {tracking_number}")

    return "\n".join(lines)
