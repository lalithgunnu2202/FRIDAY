from buy_agent import buy_response
from payment_agent import pay_response
from cancel_agent import is_cancel, start_cancel, finish_cancel
from orders_agent import start_orders_view, finish_orders_view, start_paid_orders_view
from dependencies import llm, State, short_term_memory, Intent,productQuery, get_merchant_id, collection_for
from merchants import use_credits
from langchain_core.callbacks import UsageMetadataCallbackHandler
from langsmith import traceable
structured_llm=llm.with_structured_output(productQuery)

def add_usage(total: dict, used: dict) -> None:
    for key in ["input_tokens", "output_tokens", "total_tokens"]:
        total[key] = total.get(key, 0) + used.get(key, 0)

def call_llm(model, prompt: str, user_id: str, usage: dict):
    handler = UsageMetadataCallbackHandler()
    result = model.invoke(prompt, config={"callbacks": [handler]})

    # One handler can see several models, so add up all of them
    tokens = 0
    for model_usage in handler.usage_metadata.values():
        tokens += model_usage.get("total_tokens", 0)
        add_usage(usage, model_usage)

    use_credits(get_merchant_id(user_id), tokens)
    return result

def get_products(result: str, state:State):
    print(result)
    products=collection_for(state.get("user_id"), "products")
    if result.product_id:
        prod=products.find_one(
            {"prod_id": result.product_id},
            {"_id": 0}
        )
        if prod:
            return [prod]
        else:
            return []

    filters = []

    if result.product_type:
        filters.append({
            "$or": [
                {"title": {"$regex": result.product_type, "$options": "i"}},
                {"body_html": {"$regex": result.product_type, "$options": "i"}},
                {"tags": {"$regex": result.product_type, "$options": "i"}},
                {"type": {"$regex": result.product_type, "$options": "i"}},
                {"handle": {"$regex": result.product_type, "$options": "i"}},
            ]
        })

    if result.max_price:
        filters.append({
            "price": {"$lte": result.max_price}
        })

    mongo_filter = {"$and": filters} if filters else {}
    prods=list(products.find(mongo_filter, {"_id": 0}).sort("orders", -1).limit(3))
    if len(prods):
        return prods
    else:
        return []

def availability_text(prod: dict) -> str:
    if prod.get("stock_available", 0) > 0:
        return "Available"
    return "Unavailable"

def final_prods(result:str,state:State):
    prods=get_products(result,state)
    if len(prods)>1:
        # Several matches: the customer must pick one by product id
        short_term_memory.update(state.get("user_id"),**{"prod_id":None})
        replies=[]
        for prod in prods[:3]:
            title=prod["title"]
            desc=prod["body_html"]
            price=prod["price"]
            prod_id=prod["prod_id"]
            img_link=prod.get("image_src")
            msg=f"name: {title} \ndescription: {desc} \nprice: {price} \navailability: {availability_text(prod)} \nproduct id: {prod_id} \nUse product id to choose product"
            if img_link:
                replies.append([msg,img_link])
            else:
                replies.append([msg])
        return replies
    elif len(prods)==1:
        prod=prods[0]
        title=prod["title"]
        desc=prod["body_html"]
        price=prod["price"]
        img_link=prod["image_src"]
        prod_id=prod["prod_id"]
        short_term_memory.update(state.get("user_id"),**{"prod_id":prod_id})
        msg=f"name: {title} \ndescription: {desc} \nprice: {price} \navailability: {availability_text(prod)} \nproduct id: {prod_id}"
        return [msg,img_link]
    else:
        return ["No product found"]


def follow_up(query,state:State, usage: dict):
    """this is a follow-up question answering tool. if query looks like a followup question about any product. choose this tool"""
    memory=short_term_memory.get(state.get("user_id"))
    prod_id=memory["prod_id"]
    short_term_memory.update(state.get("user_id"),**{"prod_id":prod_id})
    products=collection_for(state.get("user_id"), "products")
    prod=products.find_one(
            {"prod_id": prod_id},
            {"_id": 0}
        )
    if prod:
        prompt = f"""
            Current Product:

            {prod}

            User Question:

            {query}

            Answer only using the product information above. If it does not cover the question, say you don't have that information.
            Keep the answer as short as possible and end with a one-line call to action to buy.
            """
        response=call_llm(llm, prompt, state.get("user_id"), usage)
        return [response.content]
    else:
        return []

def answer_other(query: str, user_id: str, usage: dict) -> list:
    prompt = f"""
        You are a shopping assistant bot. You can show products, answer questions about a product,
        place orders, cancel orders, take payments and list paid or unpaid orders. You cannot track shipments or handle returns.

        User message:

        {query}

        Reply with the fewest words possible.
        If the message is a greeting, reply in at most 4 words.
        Do not make up facts. If you cannot help, say so briefly and mention what you can do.
        """
    response = call_llm(llm, prompt, user_id, usage)
    return [response.content]

def start_buy(result, state: State, memory: dict) -> list:
    user_id = state.get("user_id")

    if result.product_id:
        products = collection_for(user_id, "products")
        prod = products.find_one({"prod_id": result.product_id}, {"_id": 0})
        if prod is None:
            return [f"Product id {result.product_id} does not exist. Please check the id and try again."]
        short_term_memory.update(user_id, **{"prod_id": result.product_id})
        return buy_response(state)

    # After a list of products no product is chosen yet
    if not memory.get("prod_id"):
        return ["Please send the product id of the product you want to buy."]

    return buy_response(state)

# Makes everything done for one message show up as a single trace
@traceable(name="Handle message")
def agent(query, user_id: str, usage: dict | None = None):
    # The caller passes a dict to get the token counts of this message back
    if usage is None:
        usage = {}

    state = {
        "messages": [],
        "price": None,
        "user_id": user_id,
        "variants": None,
    }

    memory = short_term_memory.get(user_id)

    if memory is None:
        memory = {
            "user_id": user_id,
            "prod_id": "c5", #change this according to the trending product.
            "pay_flow_active": False,
            "buy_flow_active": False
        }

        short_term_memory.update(**memory)
    # Cancel is checked before the buy/pay flags so it works in the middle of those flows
    if memory.get("cancel_flow_active"):
        cancel_reply = finish_cancel(user_id, query, memory)
        if cancel_reply is not None:
            return cancel_reply

    if is_cancel(query):
        return start_cancel(user_id)

    if memory.get("orders_flow_active"):
        orders_reply = finish_orders_view(user_id, query, memory, state)
        if orders_reply is not None:
            return orders_reply

    query_2=f"""Previous product id (context only, do not copy it into product_id): {memory.get("prod_id")}\nCurrent query: {query}"""
    # Check active flows ONLY if not a payment intent
    # (prevents stale buy_flow from hijacking payment)
    if memory and memory.get("pay_flow_active"):
        short_term_memory.update(user_id, pay_flow_active=False)
        return pay_response(state, resume_value=query)

    if memory and memory.get("buy_flow_active"):
        short_term_memory.update(user_id, buy_flow_active=False)
        return buy_response(state, resume_value=query)

    result = call_llm(structured_llm, query_2, user_id, usage)
    print(result)
    if result.intent == Intent.BROWSE_PRODUCTS:
        return final_prods(result, state)
    if result.intent == Intent.BUY_PRODUCT:
        return start_buy(result, state, memory)
    if result.intent == Intent.FOLLOW_UP_QUESTIONS:
        return follow_up(query, state, usage)
    if result.intent == Intent.PAYMENT:
        return pay_response(state)
    if result.intent == Intent.UNPAID_ORDERS:
        return start_orders_view(user_id)
    if result.intent == Intent.PAID_ORDERS:
        return start_paid_orders_view(user_id)
    if result.intent == Intent.CANCEL_ORDER:
        return start_cancel(user_id)
    if result.intent == Intent.OTHER:
        return answer_other(query, user_id, usage)
    return ["I am having trouble understanding that. Could you rephrase?"]
