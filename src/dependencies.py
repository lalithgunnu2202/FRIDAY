from langchain.chat_models import init_chat_model
from langgraph.checkpoint.mongodb import MongoDBSaver
import os
import re
from dotenv import load_dotenv
from pymongo import MongoClient
from pymongo.collection import Collection
from pymongo.errors import DuplicateKeyError
import uuid
from typing_extensions import Annotated, TypedDict
from langgraph.graph.message import add_messages
from datetime import datetime,timezone
from pydantic import BaseModel, Field
from enum import Enum
from typing import Optional
from langsmith import tracing_context

load_dotenv()
os.environ["OPENROUTER_API_KEY"]=os.getenv("CUSTOM_API_KEY")
os.environ["GEMINI_API_KEY"]=os.getenv("GEMINI_API_KEY")

def no_trace(func):
    def wrapper(*args, **kwargs):
        with tracing_context(enabled=False):
            return func(*args, **kwargs)
    return wrapper


llm = init_chat_model(model="openrouter/free", model_provider="openrouter")
print(llm)

@no_trace
def get_collection(db_name:str,col_name:str)->Collection:
    client = MongoClient(os.getenv("MONGO_URI"), serverSelectionTimeoutMS=5000)
    db=client[db_name]
    collection=db[col_name] #collections are different for different user. i will manage them in my mongodb
    return collection

@no_trace
def make_saver(name: str) -> MongoDBSaver:
    # One pair of collections per graph, because both graphs use user_id as thread_id
    client = MongoClient(os.getenv("MONGO_URI"), serverSelectionTimeoutMS=5000)
    saver = MongoDBSaver(
        client,
        db_name="Spes-AI",
        checkpoint_collection_name=f"{name}-checkpoints",
        writes_collection_name=f"{name}-checkpoint-writes",
    )
    return saver

@no_trace
def reserve_order_id(max_tries: int = 3) -> Optional[str]:
    orders = get_collection("Spes-AI", "Orders")

    # Safe to call every time: Mongo does nothing if the index already exists
    orders.create_index("order_id", unique=True)

    for _ in range(max_tries):
        order_id = f"ORD{uuid.uuid4().hex[:5].upper()}"
        try:
            orders.insert_one({"order_id": order_id, "payment_status": 0})
        except DuplicateKeyError:
            # Id already used by another order, try a new one
            continue
        return order_id

    return None

@no_trace
def list_unpaid_orders(user_id: str) -> list:
    orders = get_collection("Spes-AI", "Orders")
    query = {
        "user_id": user_id,
        "payment_status": 0,
        "cancelled": {"$ne": 1},
    }
    unpaid = list(orders.find(query, {"_id": 0}))
    return unpaid

@no_trace
def list_paid_orders(user_id: str) -> list:
    orders = get_collection("Spes-AI", "Orders")
    query = {"user_id": user_id, "payment_status": 1}
    # Newest first, so recent purchases are at the top of the menu
    paid = list(orders.find(query, {"_id": 0}).sort("_id", -1))
    return paid

@no_trace
def get_last_address(user_id: str) -> Optional[str]:
    orders = get_collection("Spes-AI", "Orders")
    # Any order counts, including cancelled ones. Bare reserved ids have no user_id, so they never match
    query = {"user_id": user_id, "address": {"$exists": True}}
    last_order = orders.find_one(query, sort=[("_id", -1)])
    if last_order is None:
        return None
    return last_order["address"]

ORDER_ID_PATTERN = re.compile(r"ORD[0-9A-F]{5}")


class MemoryManager:
    def __init__(self, collection):
        self.collection = collection

    def update(self, user_id, **kwargs):
        kwargs["updated_at"] = datetime.now(timezone.utc)

        self.collection.update_one(
            {"user_id": user_id},
            {"$set": kwargs},
            upsert=True
        )

    def get(self, user_id):
        return self.collection.find_one({"user_id": user_id})  #should use **state["memory"] while i am willing to update only particular field


class Intent(str, Enum):
    BROWSE_PRODUCTS="get_products"
    FOLLOW_UP_QUESTIONS="follow_up"
    BUY_PRODUCT="buy_product"
    PAYMENT="payment"
    UNPAID_ORDERS="unpaid_orders"
    PAID_ORDERS="paid_orders"

class productQuery(BaseModel):
    product_type: str | None=None
    color: str | None=None
    max_price: float| None=None
    product_id: str | None=None
    intent: Intent | None = Field(
        default=None,
        description="""
        User intent classification:
        strictly classify them to one of the following intents. dont leave it none
        get_products: User wants product recommendations or product search or show <type>.
        follow_up: User is asking a question regarding previous product. either by mentioning it or without mentioning it
        buy_product: user wants to buy the product.
        payment: if user wants to pay. if they want to make the payment
        unpaid_orders: user wants to see, list or check their unpaid or pending orders
        paid_orders: user wants to see their placed, paid, confirmed or past orders
        """
    )

short_term_memory=MemoryManager(get_collection("Spes-AI","short-term-memory"))
products=get_collection("Spes-AI","products")

class State(TypedDict, total=False):      # ← add total=False
    messages: Annotated[list, add_messages]
    price: Optional[float]
    user_id: Optional[str]
    variants: Optional[dict]
    approval_status: bool
    order_id: Optional[str]
    chosen_order_id: Optional[str]
    payment_url: Optional[str]
    expires_at: Optional[int]
    cancel_status:bool
    address: Optional[str]
    address_choice: Optional[str]
    address_confirm: Optional[str]
    stop_reason: Optional[str]


@no_trace
def describe_order(order: dict) -> str:
    prod = products.find_one({"prod_id": order.get("prod_id")}, {"_id": 0, "title": 1})
    title = prod.get("title", "Product") if prod else "Product"
    return f"{order['order_id']} - {title} - Rs {order.get('price')}"


def pick_choice(text: str, options: list) -> Optional[str]:
    cleaned = text.strip()
    if cleaned.isdigit():
        number = int(cleaned)
        if 1 <= number <= len(options):
            return options[number - 1]
        return None

    found = ORDER_ID_PATTERN.search(cleaned.upper())
    if found:
        return found.group()
    return None
