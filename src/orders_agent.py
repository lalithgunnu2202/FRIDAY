from datetime import datetime, timedelta, timezone
from typing import Optional

from dependencies import short_term_memory, collection_for, list_unpaid_orders, list_paid_orders, describe_order, pick_choice
from payment_agent import pay_response, link_has_expired, format_expiry

QUIT_WORDS = ["back", "quit", "exit", "no"]
PROMPT_TIMEOUT = timedelta(minutes=10)
# The statuses are set by the brand in web_part/orders.py
SHIPPING_TEXT = {
    "processing": "Your order is confirmed and being prepared.",
    "shipped": "Your order has been shipped.",
    "delivered": "Your order has been delivered.",
}


def clear_orders_view(user_id: str) -> None:
    short_term_memory.update(
        user_id,
        orders_flow_active=False,
        orders_options=[],
        orders_selected=None,
        orders_mode=None,
    )


def view_expired(memory: dict) -> bool:
    started_at = memory.get("orders_started_at")
    if started_at is None:
        return True

    # Mongo returns naive datetimes, they are stored as UTC
    if started_at.tzinfo is None:
        started_at = started_at.replace(tzinfo=timezone.utc)

    age = datetime.now(timezone.utc) - started_at
    return age > PROMPT_TIMEOUT


def start_orders_view(user_id: str) -> list:
    unpaid_orders = list_unpaid_orders(user_id)
    if not unpaid_orders:
        return ["You have no unpaid orders."]

    options = [order["order_id"] for order in unpaid_orders]
    lines = [f"{number}. {describe_order(order)}" for number, order in enumerate(unpaid_orders, start=1)]
    menu = "\n".join(lines)
    msg = (
        f"Your unpaid orders:\n{menu}\n\n"
        'Reply with the number or the order id to see details. Reply "back" to close.'
    )

    short_term_memory.update(
        user_id,
        orders_flow_active=True,
        orders_options=options,
        orders_selected=None,
        orders_started_at=datetime.now(timezone.utc),
    )
    return [msg]


def show_order_details(user_id: str, order_id: str) -> Optional[str]:
    orders = collection_for(user_id, "Orders")
    order = orders.find_one({"order_id": order_id, "user_id": user_id}, {"_id": 0})

    # Same reply for missing and not-owned orders so ids cannot be probed
    if order is None:
        return None
    if order.get("payment_status") == 1 or order.get("cancelled") == 1:
        return None

    products = collection_for(user_id, "products")
    prod = products.find_one({"prod_id": order.get("prod_id")}, {"_id": 0, "title": 1})
    title = prod.get("title", "Product") if prod else "Product"

    if order.get("payment_url") is None:
        link_text = "No payment link yet, one will be made when you pay"
    elif link_has_expired(order):
        link_text = "Expired, a new one will be made when you pay"
    else:
        link_text = f"Valid until {format_expiry(order.get('expires_at'))}"

    return (
        f"Order ID: {order_id}\n"
        f"Product: {title}\n"
        f"Price: Rs {order.get('price')}\n"
        f"Address: {order.get('address')}\n"
        f"Payment link: {link_text}\n\n"
        'Reply "pay" to get the payment link, or "back" to close.'
    )


def finish_orders_view(user_id: str, reply: str, memory: dict, state: dict) -> Optional[list]:
    """Returns the reply to send, or None when the message is not an answer to the view."""
    if view_expired(memory):
        clear_orders_view(user_id)
        return None

    if memory.get("orders_mode") == "paid":
        return finish_paid_orders_view(user_id, reply, memory)

    cleaned = reply.lower().strip()
    if cleaned in QUIT_WORDS:
        clear_orders_view(user_id)
        return ["Okay, closed your unpaid orders."]

    selected = memory.get("orders_selected")
    if selected is not None:
        if cleaned != "pay":
            clear_orders_view(user_id)
            return None
        clear_orders_view(user_id)
        return pay_response(state, order_id=selected)

    choice = pick_choice(reply, memory.get("orders_options", []))
    if choice is None:
        clear_orders_view(user_id)
        return None

    details = show_order_details(user_id, choice)
    if details is None:
        clear_orders_view(user_id)
        return ["Order not found. Please check your Order ID."]

    short_term_memory.update(user_id, orders_selected=choice)
    return [details]


def start_paid_orders_view(user_id: str) -> list:
    paid_orders = list_paid_orders(user_id)
    if not paid_orders:
        return ["You have no placed orders yet."]

    options = [order["order_id"] for order in paid_orders]
    lines = [f"{number}. {describe_order(order)}" for number, order in enumerate(paid_orders, start=1)]
    menu = "\n".join(lines)
    msg = (
        f"Your placed orders:\n{menu}\n\n"
        'Reply with the number or the order id to see details. Reply "back" to close.'
    )

    short_term_memory.update(
        user_id,
        orders_flow_active=True,
        orders_mode="paid",
        orders_options=options,
        orders_selected=None,
        orders_started_at=datetime.now(timezone.utc),
    )
    return [msg]


def show_paid_order_details(user_id: str, order_id: str) -> Optional[str]:
    orders = collection_for(user_id, "Orders")
    order = orders.find_one({"order_id": order_id, "user_id": user_id}, {"_id": 0})

    # Same reply for missing, not-owned and unpaid orders so ids cannot be probed
    if order is None:
        return None
    if order.get("payment_status") != 1 or order.get("cancelled") == 1:
        return None

    products = collection_for(user_id, "products")
    prod = products.find_one({"prod_id": order.get("prod_id")}, {"_id": 0, "title": 1})
    title = prod.get("title", "Product") if prod else "Product"
    shipping_status = order.get("shipping_status", "processing")

    tracking_text = ""
    if order.get("courier_name"):
        tracking_text += f"Courier: {order['courier_name']}\n"
    if order.get("tracking_number"):
        tracking_text += f"Tracking number: {order['tracking_number']}\n"

    return (
        f"Order ID: {order_id}\n"
        f"Product: {title}\n"
        f"Price: Rs {order.get('price')}\n"
        f"Shipping address: {order.get('address')}\n\n"
        f"{SHIPPING_TEXT[shipping_status]}\n"
        f"{tracking_text}\n"
        'Reply with another number or order id to see more, or "back" to close.'
    )


def finish_paid_orders_view(user_id: str, reply: str, memory: dict) -> Optional[list]:
    """Returns the reply to send, or None when the message is not an answer to the view."""
    cleaned = reply.lower().strip()
    if cleaned in QUIT_WORDS:
        clear_orders_view(user_id)
        return ["Okay, closed your orders."]

    choice = pick_choice(reply, memory.get("orders_options", []))
    if choice is None:
        clear_orders_view(user_id)
        return None

    details = show_paid_order_details(user_id, choice)
    if details is None:
        clear_orders_view(user_id)
        return ["Order not found. Please check your Order ID."]

    return [details]
