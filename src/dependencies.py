from langchain.chat_models import init_chat_model
from langgraph.checkpoint.mongodb import MongoDBSaver
import os
import re
from dotenv import load_dotenv
from pymongo import MongoClient
from pymongo.collection import Collection
from pymongo.errors import DuplicateKeyError, PyMongoError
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

# Holds the merchants collection and the LangGraph checkpoints.
# Each merchant's own products, orders and memory live in the db_name saved on its row
PLATFORM_DB = "Spes-AI"

# One client for the whole process: it keeps its own connection pool
mongo_client = MongoClient(os.getenv("MONGO_URI"), serverSelectionTimeoutMS=5000)

@no_trace
def get_collection(db_name:str,col_name:str)->Collection:
    db=mongo_client[db_name]
    collection=db[col_name] #collections are different for different user. i will manage them in my mongodb
    return collection

db_names = {}

def get_db_name(merchant_id: str) -> str:
    saved_name = db_names.get(merchant_id)
    if saved_name is not None:
        return saved_name

    merchants = get_collection(PLATFORM_DB, "merchants")
    merchant = merchants.find_one({"merchant_id": merchant_id}, {"db_name": 1})
    if merchant is None or not merchant.get("db_name"):
        raise ValueError(f"Merchant {merchant_id} has no database set")

    # Kept for the life of the process, so a changed db_name needs a restart
    db_names[merchant_id] = merchant["db_name"]
    return merchant["db_name"]

def merchant_collection(merchant_id: str, col_name: str) -> Collection:
    db_name = get_db_name(merchant_id)
    return get_collection(db_name, col_name)

def collection_for(user_id: str, col_name: str) -> Collection:
    merchant_id = get_merchant_id(user_id)
    return merchant_collection(merchant_id, col_name)

@no_trace
def make_saver(name: str) -> MongoDBSaver:
    # One pair of collections per graph, because both graphs use user_id as thread_id
    client = MongoClient(os.getenv("MONGO_URI"), serverSelectionTimeoutMS=5000)
    saver = MongoDBSaver(
        client,
        db_name=PLATFORM_DB,
        checkpoint_collection_name=f"{name}-checkpoints",
        writes_collection_name=f"{name}-checkpoint-writes",
    )
    return saver

@no_trace
def reserve_order_id(user_id: str, max_tries: int = 3) -> Optional[str]:
    orders = collection_for(user_id, "Orders")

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
    orders = collection_for(user_id, "Orders")
    query = {
        "user_id": user_id,
        "payment_status": 0,
        "cancelled": {"$ne": 1},
    }
    unpaid = list(orders.find(query, {"_id": 0}))
    return unpaid

@no_trace
def list_paid_orders(user_id: str) -> list:
    orders = collection_for(user_id, "Orders")
    query = {"user_id": user_id, "payment_status": 1, "cancelled": {"$ne": 1}}
    # Newest first, so recent purchases are at the top of the menu
    paid = list(orders.find(query, {"_id": 0}).sort("_id", -1))
    return paid

@no_trace
def get_last_address(user_id: str) -> Optional[str]:
    orders = collection_for(user_id, "Orders")
    # Any order counts, including cancelled ones. Bare reserved ids have no user_id, so they never match
    query = {"user_id": user_id, "address": {"$exists": True}}
    last_order = orders.find_one(query, sort=[("_id", -1)])
    if last_order is None:
        return None
    return last_order["address"]

ORDER_ID_PATTERN = re.compile(r"ORD[0-9A-F]{5}")


def make_user_id(merchant_id: str, telegram_id: str) -> str:
    # The same customer on two merchants' bots must not share memory or orders
    return f"{merchant_id}:{telegram_id}"


def split_user_id(user_id: str) -> tuple[str, str]:
    merchant_id, separator, telegram_id = user_id.partition(":")
    if separator == "":
        raise ValueError(f"user_id has no merchant part: {user_id}")
    return merchant_id, telegram_id


def get_merchant_id(user_id: str) -> str:
    merchant_id, _ = split_user_id(user_id)
    return merchant_id


CHAT_PREVIEW_LENGTH = 80


@no_trace
def save_message(
    user_id: str,
    sender: str,
    text: str,
    image_url: Optional[str] = None,
    name: Optional[str] = None,
    usage: Optional[dict] = None,
    trace_id: Optional[str] = None,
) -> None:
    """Keep a copy of one chat message for the admin's Chats page. sender is "customer" or "bot"."""
    now = datetime.now(timezone.utc)
    message = {"user_id": user_id, "sender": sender, "text": text, "created_at": now}
    if image_url:
        message["image_url"] = image_url
    if usage:
        message["usage"] = usage
    if trace_id:
        message["trace_id"] = trace_id

    # One small record per customer, so the chat list never has to scan all messages
    summary = {"last_text": text[:CHAT_PREVIEW_LENGTH], "updated_at": now}
    if name:
        summary["name"] = name

    try:
        collection_for(user_id, "chat-messages").insert_one(message)
        collection_for(user_id, "chats").update_one({"_id": user_id}, {"$set": summary}, upsert=True)
    except (PyMongoError, ValueError) as e:
        # A missing copy must not stop the customer from getting a reply
        print(f"ERROR: Could not save a chat message: {type(e).__name__}")


@no_trace
def read_takeover(user_id: str) -> Optional[dict]:
    """Return whether a representative has this chat, or None if that could not be checked."""
    try:
        chats = collection_for(user_id, "chats")
        summary = chats.find_one({"_id": user_id}, {"takeover_name": 1, "takeover_count": 1})
    except (PyMongoError, ValueError) as e:
        print(f"ERROR: Could not check for a takeover: {type(e).__name__}")
        return None

    summary = summary or {}
    return {
        "is_active": bool(summary.get("takeover_name")),
        "count": summary.get("takeover_count", 0),
    }


class MemoryManager:
    def find_collection(self, user_id):
        # Each merchant keeps its own memory collection
        return collection_for(user_id, "short-term-memory")

    def update(self, user_id, **kwargs):
        kwargs["updated_at"] = datetime.now(timezone.utc)

        self.find_collection(user_id).update_one(
            {"user_id": user_id},
            {"$set": kwargs},
            upsert=True
        )

    def get(self, user_id):
        return self.find_collection(user_id).find_one({"user_id": user_id})  #should use **state["memory"] while i am willing to update only particular field


class Intent(str, Enum):
    BROWSE_PRODUCTS="get_products"
    FOLLOW_UP_QUESTIONS="follow_up"
    BUY_PRODUCT="buy_product"
    PAYMENT="payment"
    UNPAID_ORDERS="unpaid_orders"
    PAID_ORDERS="paid_orders"
    CANCEL_ORDER="cancel_order"
    OTHER="other"

class productQuery(BaseModel):
    product_type: str | None=Field(
        default=None,
        description="Kind of product the user is searching for, like 'shoes'. Only for get_products."
    )
    color: str | None=Field(
        default=None,
        description="Color the user asked for. Leave empty if not mentioned."
    )
    max_price: float | None=Field(
        default=None,
        description="Maximum price the user mentioned. Leave empty if not mentioned."
    )
    product_id: str | None=Field(
        default=None,
        description="Only fill this if the user typed a product id in the current query. Never copy it from the previous product id."
    )
    intent: Intent = Field(
        description="""
        Classify the current query into exactly one intent:
        get_products: user wants to search, browse or see products. Example: "show me shoes under 2000".
        follow_up: user asks a question about the previous product (price, size, material, stock). Example: "is it available in black?"
        buy_product: user wants to buy or order a product. Example: "I want to buy this", "buy c5".
        payment: user wants to pay for an order now. Example: "I want to pay", "send payment link".
        unpaid_orders: user wants to see or list orders that are unpaid or pending. Example: "show my pending orders".
        paid_orders: user wants to see orders that are already paid or confirmed. Example: "show my paid orders".
        cancel_order: user wants to cancel an order, paid or unpaid. Example: "I want to cancel my paid order".
        other: greetings, order tracking, returns, policy questions, or anything not covered above. Example: "hi", "where is my order?".
        Tie-breaks: "pay" wins over the order lists. "Show/list my orders" with no paid or unpaid word is other.
        Use follow_up only for questions about a product, never for general questions.
        """
    )

short_term_memory=MemoryManager()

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
    products = collection_for(order["user_id"], "products")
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
