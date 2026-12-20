from dependencies import State, short_term_memory, collection_for, no_trace, make_saver, list_unpaid_orders, describe_order, pick_choice
from merchants import get_merchant, read_secret
from langgraph.types import interrupt
import razorpay
from dotenv import load_dotenv
import os
import time
import traceback
from datetime import datetime, timedelta, timezone
from typing import Optional
from langchain_core.messages import AIMessage
from langgraph.graph import StateGraph,START,END
from langsmith import traceable

# Razorpay rejects expire_by less than 15 minutes ahead, so this cannot be lowered
LINK_EXPIRY_MINUTES = 16
IST = timezone(timedelta(hours=5, minutes=30))

@traceable(name="order id to pay msg")
def order_details(state: State):
    user_id = state.get("user_id")
    unpaid_orders = list_unpaid_orders(user_id)
    if not unpaid_orders:
        return {
            "messages": [AIMessage(content="You have no unpaid orders to pay.")],
            "order_id": None,
            "payment_url": None,
        }

    # The unpaid orders view already picked an order, so skip the menu
    order_id = state.get("chosen_order_id")
    if order_id is None:
        order_id = ask_which_order(user_id, unpaid_orders)

    if order_id is None:
        return {
            "messages": [AIMessage(content=(
                "That is not a valid choice, so the payment flow is ending. "
                'To pay, say "I want to pay" again and pick an order from the list.'
            ))],
            "order_id": None,
            "payment_url": None,
        }

    orders_collection = collection_for(user_id, "Orders")
    order = orders_collection.find_one({"order_id": order_id}, {"_id": 0})

    # Same message for missing and not-owned orders so users cannot probe which ids exist
    not_found = {
        "messages": [AIMessage(content="Order not found. Please check your Order ID.")],
        # Clear values saved from an earlier run, the checkpoint keeps them per user
        "order_id": None,
        "payment_url": None,
    }
    if not order:
        return not_found

    if order.get("user_id") != state.get("user_id"):
        return not_found

    if order.get("cancelled") == 1:
        return {
            "messages": [AIMessage(content="This order was cancelled, so it cannot be paid.")],
            "order_id": None,
            "payment_url": None,
        }

    # Already paid: skip the link so the customer does not pay twice
    if order.get("payment_status") == 1:
        return {
            "messages": [AIMessage(content="Order is already confirmed you need not pay again")],
            "order_id": None,
            "payment_url": None,
        }

    # Stock is only reduced after payment, so it can run out while the order waits unpaid
    products = collection_for(user_id, "products")
    prod = products.find_one({"prod_id": order.get("prod_id")}, {"stock_available": 1})
    if prod is None or prod.get("stock_available", 0) <= 0:
        return {
            "messages": [AIMessage(content=(
                f"Sorry, the product in order {order_id} is out of stock, so we cannot take payment for it. "
                'You can cancel this order by saying "cancel".'
            ))],
            "order_id": None,
            "payment_url": None,
        }

    payment_url = order.get("payment_url")
    expires_at = order.get("expires_at")
    if payment_url is None or link_has_expired(order):
        payment = make_link_for_order(orders_collection, order)
        if payment is None:
            return {
                "messages": [AIMessage(content="Sorry, we could not create your payment link right now. Please try again.")],
                "order_id": None,
                "payment_url": None,
            }
        payment_url = payment["payment_url"]
        expires_at = payment["expires_at"]

    return {
        "price": order["price"],
        "order_id": order_id,
        "payment_url": payment_url,
        "expires_at": expires_at
    }

def ask_which_order(user_id: str, unpaid_orders: list) -> Optional[str]:
    order_ids = [order["order_id"] for order in unpaid_orders]
    lines = [f"{number}. {describe_order(order)}" for number, order in enumerate(unpaid_orders, start=1)]
    menu = "\n".join(lines)
    reply = interrupt(
        f"Which order do you want to pay for?\n{menu}\n\n"
        "Reply with the number or the order id."
    )
    short_term_memory.update(user_id, buy_flow_active=False, pay_flow_active=False)
    return pick_choice(reply, order_ids)

def link_has_expired(order: dict) -> bool:
    expires_at = order.get("expires_at")
    # Orders from before expiry was added have no expires_at, keep their link
    if expires_at is None:
        return False
    return expires_at <= time.time()

def format_expiry(expires_at: Optional[int]) -> str:
    if expires_at is None:
        return "Not set"
    expiry_time = datetime.fromtimestamp(expires_at, tz=IST)
    return expiry_time.strftime("%d %b %Y, %I:%M %p IST")

@no_trace
def make_link_for_order(orders_collection, order: dict) -> Optional[dict]:
    try:
        payment = create_payment_link(
            merchant_id=order["merchant_id"],
            order_id=order["order_id"],
            amount=order["price"],
            customer_name="Lark-AI",
            customer_phone=None
        )
    except (razorpay.errors.BadRequestError, razorpay.errors.ServerError, razorpay.errors.GatewayError) as e:
        print(f"WARNING: Could not create payment link for {order['order_id']}: {e}")
        return None

    orders_collection.update_one(
        {"order_id": order["order_id"]},
        {"$set": {
            "payment_link_id": payment["payment_link_id"],
            "payment_url": payment["payment_url"],
            "expires_at": payment["expires_at"]
        }}
    )
    return payment

load_dotenv()

@no_trace
def get_razorpay_client(merchant_id: str) -> razorpay.Client:
    merchant = get_merchant(merchant_id)
    if merchant is None:
        raise ValueError(f"Unknown merchant: {merchant_id}")

    key_id = read_secret(merchant, "razorpay_key_id")
    key_secret = read_secret(merchant, "razorpay_key_secret")
    return razorpay.Client(auth=(key_id, key_secret))

@traceable(name="Created Payment link")
def create_payment_link(
    merchant_id: str,
    order_id: str,
    amount: float,
    customer_name: str,
    customer_phone: str
):
    client = get_razorpay_client(merchant_id)
    expires_at = int(time.time()) + LINK_EXPIRY_MINUTES * 60
    payment_link = client.payment_link.create({
        "amount": int(round(amount * 100)),   # paise; round, because 19.99 * 100 is 1998.999...
        "currency": "INR",
        "accept_partial": False,
        "expire_by": expires_at,
        "reference_id": order_id,
        "description": f"Payment for Order {order_id}",
        "notes":{
            "order_id":order_id
        },
        "customer": {
            "name": customer_name,
            "contact": customer_phone
        },
        "notify": {
            "sms": True,
            "email": False
        },
        "reminder_enable": True
    })

    return {
        "payment_link_id": payment_link["id"],
        "payment_url": payment_link["short_url"],
        "expires_at": expires_at
    }

@traceable(name="payment link and payment")
def payment_agent(state: State):
    order_id = state["order_id"]
    
    # 1. Pause the graph and wait for user input
    msg1 = interrupt(f"""
    Order ID: {order_id}

    Amount: ₹{state['price']}

    Complete payment:
    {state["payment_url"]}

    This link will expire at {format_expiry(state.get("expires_at"))}.

    After payment, your order will be automatically confirmed. Please type "paid" to get details.
    """)

    # 2. Check what the user typed (optional, but good for validation)
    user_input = msg1.lower().strip()
    
    # 3. Query the database CORRECTLY using a dictionary
    orders = collection_for(state["user_id"], "Orders")
    order = orders.find_one({"order_id": order_id})

    # 4. Safely check if the order exists AND the payment status is updated
    if order and order.get("payment_status") == 1:
        msg2 = f"""
        Order ID: {order_id}\n\nAmount: ₹{state['price']}\n\nPayment is successful. We will contact you as we dispatch the order.\n\nHave a great shopping!
        """
        return {"messages": [AIMessage(content=msg2)]}
        
    else:
        msg3 = f"""
        Order ID: {order_id}\n\nAmount: ₹{state['price']}\n\nIt seems like your payment hasn't been received yet or failed. You can try again using the same link.
        """
        return {"messages": [AIMessage(content=msg3)]}

@traceable(name="Cancelling Order")
def cancel_order(state:State):
    msg = "Payment process cancelled. Feel free to explore more products!"
    short_term_memory.update(state["user_id"], pay_flow_active=False)
    return {
        "messages": [AIMessage(content=msg)]
    }

@no_trace
def cancel_router(state: State):
    if state.get("cancel_status"):
        return "cancel_order"
    return "continue"

@no_trace
def order_router(state: State):
    if state.get("cancel_status"):
        return "cancel_order"
    if not state.get("order_id"):
        return "end"
    return "continue"

@no_trace
def init_state(state: State):
    return {"user_id": state.get("user_id"), "cancel_status":False}

pay_build=StateGraph(State)

pay_build.add_node("init_state", init_state)
pay_build.add_node("order_details", order_details)
pay_build.add_node("payment_agent", payment_agent)
pay_build.add_node("cancel_order", cancel_order)

pay_build.add_edge(START, "init_state")

pay_build.add_conditional_edges(
    "init_state",
    cancel_router,
    {
        "continue": "order_details",
        "cancel_order": "cancel_order"
    }
)

pay_build.add_conditional_edges(
    "order_details",
    order_router,
    {
        "continue": "payment_agent",
        "cancel_order": "cancel_order",
        "end": END
    }
)

pay_build.add_conditional_edges(
    "payment_agent",
    cancel_router,
    {
        "continue": END,
        "cancel_order": "cancel_order"
    }
)

pay_build.add_edge("cancel_order", END)
pay_graph=pay_build.compile(checkpointer=make_saver("pay"))

from langgraph.types import Command

@traceable(name="Payment Agent called")
def pay_response(state: State, resume_value: str = None, order_id: str = None):
    config = {"configurable": {"thread_id": state.get("user_id")}}
    user_id = state.get("user_id")

    # Always set it, the checkpoint would otherwise keep the id from the last run
    state = {**state, "chosen_order_id": order_id}

    try:
        if resume_value is not None:
            result = pay_graph.invoke(Command(resume=resume_value), config=config)
        else:
            result = pay_graph.invoke(state, config=config)
    except Exception as e:
        traceback.print_exc()
        short_term_memory.update(user_id, pay_flow_active=False)
        return ["Sorry, something went wrong. Please try again."]

    if "__interrupt__" in result:
        short_term_memory.update(user_id, pay_flow_active=True)  # still in progress
        return [result["__interrupt__"][0].value]

    # Graph reached END — clean up
    short_term_memory.update(user_id, buy_flow_active=False, pay_flow_active=False)
    messages = result.get("messages", [])
    return [messages[-1].content] if messages else ["Payment completed!"]

