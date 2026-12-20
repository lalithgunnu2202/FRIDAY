from dependencies import State, short_term_memory, no_trace, reserve_order_id, make_saver, get_last_address, split_user_id, collection_for
from langgraph.types import interrupt
from langgraph.graph import StateGraph, START, END
from langchain_core.messages import HumanMessage, AIMessage
from langsmith import traceable

@traceable(name="Process Order Approval")
def approve(state: State):
    user_id = state.get("user_id")
    memory = short_term_memory.get(user_id)

    if not memory or not memory.get("prod_id"):
        return {"stop_reason": "Session expired. Please select a product again.",
                "user_id": user_id, "approval_status": False}

    products = collection_for(user_id, "products")
    prod = products.find_one({"prod_id": memory["prod_id"]}, {"_id": 0})
    if not prod:
        return {"stop_reason": "Product no longer available.",
                "user_id": user_id, "approval_status": False}

    if prod.get("stock_available", 0) <= 0:
        return {"stop_reason": "Sorry, this product is out of stock.",
                "user_id": user_id, "approval_status": False}

    price = prod.get("price")

    approval = interrupt(
        f"""Do you want to proceed with order of \n Product Name: {prod.get("title", "Product")} \nPrice: {price} \nTo proceed with order type "yes" in the chat"""
    )
    approved = approval.lower().strip() in ["yes", "Yes"]
    return {
        "price": price,
        "approval_status": approved,
        "messages": [HumanMessage(content=approval)]
    }

ADDRESS_FORMAT = (
    "Enter the address in this format\nName: John Doe\n"
    "Phone: 9876543210\n"
    "Address: 123 Main St\n"
    "City: Mumbai\n"
    "State: Maharashtra\n"
    "Pincode: 400001"
)
ADDRESS_CHOICES = {
    "1": "last", "last": "last",
    "2": "new", "new": "new",
    "3": "cancel", "cancel": "cancel",
}
CONFIRM_CHOICES = {
    "yes": "yes",
    "edit": "edit",
    "cancel": "cancel",
}

@traceable(name="choosing address")
def choose_address(state: State):
    last_address = get_last_address(state.get("user_id"))
    if last_address is None:
        return {"address_choice": "new"}

    menu = (
        f"Where should we deliver?\n\n{last_address}\n\n"
        "1. Use this last address\n"
        "2. Add a new address\n"
        "3. Cancel"
    )
    prompt = menu
    # Ask twice, then give up and cancel, same as the approval step
    for _ in range(2):
        reply = interrupt(prompt)
        choice = ADDRESS_CHOICES.get(reply.lower().strip())
        if choice == "last":
            return {"address_choice": "last", "address": last_address}
        if choice is not None:
            return {"address_choice": choice}
        prompt = f"Please reply 1, 2 or 3.\n\n{menu}"

    return {"address_choice": "cancel"}

@traceable(name="collecting address")
def enter_address(state: State):
    address = interrupt(ADDRESS_FORMAT)
    return {"address": address}

@traceable(name="confirming address")
def confirm_address(state: State):
    address = state.get("address")
    prompt = (
        f"Please check your address:\n\n{address}\n\n"
        'Reply "yes" to place the order, "edit" to enter it again, or "cancel".'
    )
    for _ in range(2):
        reply = interrupt(prompt)
        choice = CONFIRM_CHOICES.get(reply.lower().strip())
        if choice is not None:
            return {"address_confirm": choice}
        prompt = f'Please reply "yes", "edit" or "cancel".\n\n{address}'

    return {"address_confirm": "cancel"}

@traceable(name="creating order")
def create_order(state:State):
    orders=collection_for(state.get("user_id"),"Orders")
    address=state.get("address")
    if address is None:
        msg="Sorry, we could not find your address. Please try again."
        return {"messages":[AIMessage(content=msg)]}

    user_id=state.get("user_id")
    merchant_id, chat_id = split_user_id(user_id)
    memory=short_term_memory.get(user_id)
    prod_id=memory["prod_id"]

    # Stock may have run out while the customer was typing the address
    products=collection_for(user_id,"products")
    prod=products.find_one({"prod_id": prod_id}, {"stock_available": 1})
    if prod is None or prod.get("stock_available", 0) <= 0:
        msg="Sorry, this product just went out of stock."
        return {"messages":[AIMessage(content=msg)]}

    order_id=reserve_order_id(user_id)
    if order_id is None:
        msg="Sorry, we could not create your order right now. Please try again."
        return {"messages":[AIMessage(content=msg)]}

    # The payment link is created later, in the payment flow
    result = orders.update_one(
        {"order_id": order_id},
        {"$set": {
            "user_id": user_id,
            "merchant_id": merchant_id,
            # Raw Telegram id, so the webhook can message the customer
            "chat_id": chat_id,
            "address":address,
            "price":state["price"],
            "prod_id":prod_id,
            "payment_status":0,
            "cancelled":0
        }}
    )
    if result.matched_count == 0:
        msg="Sorry, we could not save your order right now. Please try again."
        return {"messages":[AIMessage(content=msg)]}

    short_term_memory.update(state.get("user_id"),**{"price":state["price"]})
    msg=f"""These are your order details.\nOrder ID: {order_id}\nPrice:{state['price']}\nAddress:{address}\nWe have successfully saved your Address for this order.\n\nFinish the payment process by writing "I want to pay" to confirm the order."""
    return {"messages":[AIMessage(content=msg)]}

@traceable(name="Cancelling Order")
def cancel_order(state:State):
    msg=f"Sorry to know you want to cancel the order. Feel free to get served by US."
    short_term_memory.update(state["user_id"], buy_flow_active=False)
    return {
        "messages":[AIMessage(content=msg)]
    }

@traceable(name="Stopping Order")
def stop_buy(state: State):
    # The customer did not cancel, so show the real reason instead of the cancel text
    msg=state.get("stop_reason")
    short_term_memory.update(state["user_id"], buy_flow_active=False)
    return {
        "messages":[AIMessage(content=msg)]
    }

@no_trace
def cancel_router(state: State):
    if state["cancel_status"]:
        return "cancel_order"

    return "continue"

@no_trace
def init_state(state: State):
    user_id = state.get("user_id")

    short_term_memory.update(
        user_id,
        variants={}
    )

    # The checkpoint keeps values from the last run, so clear the address fields
    return {
        "user_id": user_id,
        "cancel_status": False,
        "stop_reason": None,
        "address": None,
        "address_choice": None,
        "address_confirm": None
    }


builder = StateGraph(State)

# Nodes
builder.add_node("init_state", init_state)
builder.add_node("approve", approve)
builder.add_node("choose_address", choose_address)
builder.add_node("enter_address", enter_address)
builder.add_node("confirm_address", confirm_address)
builder.add_node("create_order", create_order)
builder.add_node("cancel_order", cancel_order)
builder.add_node("stop_buy", stop_buy)


# START
builder.add_edge(START, "init_state")


# init_state → cancellation check
builder.add_conditional_edges(
    "init_state",
    cancel_router,
    {
        "continue": "approve",
        "cancel_order": "cancel_order"
    }
)


# approve → either normal flow or cancellation
def buy_router(state: State):
    if state.get("approval_status"):
        return "choose_address"

    if state.get("stop_reason"):
        return "stop_buy"

    return "cancel_order"


builder.add_conditional_edges(
    "approve",
    buy_router,
    {
        "choose_address": "choose_address",
        "stop_buy": "stop_buy",
        "cancel_order": "cancel_order"
    }
)


# choose_address → saved address skips typing, new address goes to entry
@no_trace
def address_choice_router(state: State):
    choice = state.get("address_choice")
    if choice == "last":
        return "create_order"
    if choice == "new":
        return "enter_address"
    return "cancel_order"


builder.add_conditional_edges(
    "choose_address",
    address_choice_router,
    {
        "create_order": "create_order",
        "enter_address": "enter_address",
        "cancel_order": "cancel_order"
    }
)

builder.add_edge("enter_address", "confirm_address")


# confirm_address → order, typed again, or cancel
@no_trace
def address_confirm_router(state: State):
    confirm = state.get("address_confirm")
    if confirm == "yes":
        return "create_order"
    if confirm == "edit":
        return "enter_address"
    return "cancel_order"


builder.add_conditional_edges(
    "confirm_address",
    address_confirm_router,
    {
        "create_order": "create_order",
        "enter_address": "enter_address",
        "cancel_order": "cancel_order"
    }
)


# create_order → cancellation check
builder.add_conditional_edges(
    "create_order",
    cancel_router,
    {
        "continue": END,
        "cancel_order": "cancel_order"
    }
)


# Cancellation terminates the graph
builder.add_edge("cancel_order", END)
builder.add_edge("stop_buy", END)


buy_graph = builder.compile(
    checkpointer=make_saver("buy")
)

from langgraph.types import Command

@traceable(name="Buy Agent")
def buy_response(state: State, resume_value: str = None):
    config = {"configurable": {"thread_id": state.get("user_id")}}
    user_id = state.get("user_id")

    try:
        if resume_value is not None:
            result = buy_graph.invoke(Command(resume=resume_value), config=config)
        else:
            result = buy_graph.invoke(state, config=config)
    except Exception as e:
        import traceback
        traceback.print_exc()
        short_term_memory.update(user_id, buy_flow_active=False)
        return ["Sorry, something went wrong. Please try again."]

    if "__interrupt__" in result:
        short_term_memory.update(user_id, buy_flow_active=True)  # still in progress
        return [result["__interrupt__"][0].value]

    # Graph reached END — clean up
    short_term_memory.update(user_id, buy_flow_active=False, pay_flow_active=False)
    messages = result.get("messages", [])
    return [messages[-1].content] if messages else ["Order complete!"]
