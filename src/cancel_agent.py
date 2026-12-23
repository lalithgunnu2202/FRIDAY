import re
from datetime import datetime, timedelta, timezone
from typing import Optional

import razorpay
from pymongo.collection import Collection

from dependencies import short_term_memory, collection_for, list_unpaid_orders, list_paid_orders, describe_order, pick_choice
from payment_agent import get_razorpay_client, link_has_expired

CANCEL_WORDS = ["cancel", "stop", "abort", "never mind"]
BACK_WORDS = ["no", "back", "never mind"]
MAX_CANCEL_WORDS = 6  # long messages are addresses or questions, not cancel requests
PROMPT_TIMEOUT = timedelta(minutes=10)
REQUEST_TAKEN_TEXT = "Your request has been taken. Our representative will speak to you soon."


def is_cancel(text: str) -> bool:
    lowered = text.lower().strip()
    if len(lowered.split()) > MAX_CANCEL_WORDS:
        return False

    for word in CANCEL_WORDS:
        if re.search(rf"\b{word}\b", lowered):
            return True
    return False


def clear_cancel_prompt(user_id: str) -> None:
    short_term_memory.update(
        user_id,
        cancel_flow_active=False,
        cancel_options=[],
    )


def prompt_expired(memory: dict) -> bool:
    started_at = memory.get("cancel_started_at")
    if started_at is None:
        return True

    # Mongo returns naive datetimes, they are stored as UTC
    if started_at.tzinfo is None:
        started_at = started_at.replace(tzinfo=timezone.utc)

    age = datetime.now(timezone.utc) - started_at
    return age > PROMPT_TIMEOUT


def is_shipped(order: dict) -> bool:
    # Orders paid before shipping status existed have none saved, they are not shipped
    return order.get("shipping_status", "processing") != "processing"


def start_cancel(user_id: str) -> list:
    memory = short_term_memory.get(user_id) or {}
    options = []
    lines = []

    # An order is only created after the address, so before that the buy flow is the "order"
    if memory.get("buy_flow_active"):
        options.append("draft")
        lines.append("The order you are placing right now")

    unpaid_orders = list_unpaid_orders(user_id)
    for order in unpaid_orders:
        options.append(order["order_id"])
        lines.append(describe_order(order))

    for order in list_paid_orders(user_id):
        if is_shipped(order) or order.get("cancelled") == 1:
            continue
        options.append(order["order_id"])
        lines.append(f"{describe_order(order)} (paid)")

    if not options:
        return ["You have no orders to cancel. Shipped orders cannot be cancelled."]

    numbered = [f"{number}. {line}" for number, line in enumerate(lines, start=1)]
    menu = "\n".join(numbered)
    msg = (
        f"Which one do you want to cancel?\n{menu}\n\n"
        'Reply with the number or the order id. Reply "back" to keep everything.'
    )

    short_term_memory.update(
        user_id,
        cancel_flow_active=True,
        cancel_options=options,
        cancel_started_at=datetime.now(timezone.utc),
    )
    return [msg]


def finish_cancel(user_id: str, reply: str, memory: dict) -> Optional[list]:
    """Returns the reply to send, or None when the message is not an answer to the prompt."""
    if prompt_expired(memory):
        clear_cancel_prompt(user_id)
        return None

    if reply.lower().strip() in BACK_WORDS:
        clear_cancel_prompt(user_id)
        return ["Okay, nothing was cancelled."]

    choice = pick_choice(reply, memory.get("cancel_options", []))
    clear_cancel_prompt(user_id)
    if choice is None:
        return None

    if choice == "draft":
        # The paused buy graph is dropped when the next buy starts, so only the flag needs clearing
        short_term_memory.update(user_id, buy_flow_active=False)
        return ["Okay, the order you were placing is cancelled."]

    msg = cancel_order_by_id(user_id, choice)
    return [msg]


def request_cancel(orders: Collection, order: dict) -> str:
    order_id = order["order_id"]
    shipped_text = f"Order {order_id} has already been shipped, so it cannot be cancelled."
    if is_shipped(order):
        return shipped_text

    # Money is involved, so a person decides.
    # The filter catches an order shipped a moment ago, and $min keeps the first request time
    result = orders.update_one(
        {"order_id": order_id, "shipping_status": {"$in": ["processing", None]}},
        {"$min": {"cancel_requested_at": datetime.now(timezone.utc)}},
    )
    if result.matched_count == 0:
        return shipped_text
    return REQUEST_TAKEN_TEXT


def cancel_order_by_id(user_id: str, order_id: str) -> str:
    orders = collection_for(user_id, "Orders")
    order = orders.find_one({"order_id": order_id})

    # Same reply for missing and not-owned orders so ids cannot be probed
    if order is None or order.get("user_id") != user_id:
        return "Order not found. Please check your Order ID."

    if order.get("cancelled") == 1:
        return f"Order {order_id} is already cancelled."

    if order.get("payment_status") == 1:
        return request_cancel(orders, order)

    # Cancel the link first. If Razorpay refuses (for example it was just paid),
    # we must not mark the order cancelled.
    # Orders that never reached the payment step have no link to cancel
    # An expired link is already dead at Razorpay, and cancelling it would be refused
    link_id = order.get("payment_link_id")
    if link_id is not None and not link_has_expired(order):
        try:
            client = get_razorpay_client(order["merchant_id"])
            client.payment_link.cancel(link_id)
        except (razorpay.errors.BadRequestError, razorpay.errors.ServerError, razorpay.errors.GatewayError) as e:
            print(f"WARNING: Could not cancel payment link {link_id}: {e}")
            return "Sorry, we could not cancel that order right now. If you already paid, it will be confirmed shortly. Please try again in a minute."

    # The filter keeps a payment that arrived a moment ago from being overwritten
    result = orders.update_one(
        {"order_id": order_id, "payment_status": 0},
        {"$set": {"cancelled": 1}},
    )
    if result.matched_count == 0:
        # The payment arrived after the order was read above
        return request_cancel(orders, order)

    short_term_memory.update(user_id, pay_flow_active=False)
    return f"Order {order_id} is cancelled."
