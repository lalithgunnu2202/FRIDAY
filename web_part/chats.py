import re
from datetime import datetime, timedelta, timezone

from bson import ObjectId
from pymongo.database import Database
from pymongo.errors import PyMongoError

# Same collection names and fields as save_message in src/dependencies.py, which the bot uses
MESSAGES = "chat-messages"
CHATS = "chats"
# The bot's memory collection, named as in src/dependencies.py
MEMORY = "short-term-memory"
MAX_NAME_LENGTH = 40
# Telegram allows 4096 characters, and the representative's name is put in front
MAX_REPLY_LENGTH = 4000
PREVIEW_LENGTH = 80
MAX_CHATS = 100
MAX_MESSAGES = 100
MAX_SEARCH_LENGTH = 50
# The bot, webhook and site make their own ids, so a newer message can get a smaller id.
# Each check reads this far back again, and the browser skips what it already shows
OVERLAP_SECONDS = 30
TOKEN_DAYS = 7


def create_indexes(db: Database) -> None:
    db[MESSAGES].create_index([("user_id", 1), ("_id", 1)])
    db[MESSAGES].create_index([("user_id", 1), ("created_at", 1)])
    db[CHATS].create_index("updated_at")


def save_message(db: Database, user_id: str, text: str) -> None:
    """Save a message that the webhook or the site sent to a customer."""
    now = datetime.now(timezone.utc)
    message = {"user_id": user_id, "sender": "bot", "text": text, "created_at": now}
    summary = {"last_text": text[:PREVIEW_LENGTH], "updated_at": now}

    try:
        db[MESSAGES].insert_one(message)
        db[CHATS].update_one({"_id": user_id}, {"$set": summary}, upsert=True)
    except PyMongoError as e:
        # The customer already has the message, so only the admin's copy is lost
        print(f"ERROR: Could not save a chat message: {type(e).__name__}")


def start_takeover(db: Database, user_id: str, name: str) -> bool:
    """Stop the bot replying to this customer. Return False if someone already has the chat."""
    query = {"_id": user_id, "takeover_name": {"$exists": False}}
    # The count lets the bot notice a takeover that started and ended while it was writing a reply
    changes = {"$set": {"takeover_name": name}, "$inc": {"takeover_count": 1}}
    result = db[CHATS].update_one(query, changes)
    return result.modified_count == 1


def find_takeover_name(db: Database, user_id: str) -> str:
    """Return who has taken over the chat, or an empty string while the bot has it."""
    summary = db[CHATS].find_one({"_id": user_id}, {"takeover_name": 1})
    if summary is None:
        return ""
    return summary.get("takeover_name", "")


def end_takeover(db: Database, user_id: str) -> str:
    """Give the chat back to the bot. Return the name of who left, or an empty string if nobody had it."""
    # A half-finished step is dropped first, so the next message is not read as an answer to it
    flags = {
        "buy_flow_active": False,
        "pay_flow_active": False,
        "cancel_flow_active": False,
        "orders_flow_active": False,
    }
    db[MEMORY].update_one({"user_id": user_id}, {"$set": flags})

    query = {"_id": user_id, "takeover_name": {"$exists": True}}
    before = db[CHATS].find_one_and_update(query, {"$unset": {"takeover_name": ""}})
    if before is None:
        return ""
    return before["takeover_name"]


def format_time(saved_time: datetime) -> str:
    # MongoDB returns UTC without saying so, and the browser needs to be told
    return saved_time.replace(tzinfo=timezone.utc).isoformat()


def count_week_tokens(db: Database, user_ids: list) -> dict:
    """Return the tokens each customer used in the last week. Customers with none are left out."""
    since = datetime.now(timezone.utc) - timedelta(days=TOKEN_DAYS)
    match = {"user_id": {"$in": user_ids}, "created_at": {"$gte": since}}
    group = {"_id": "$user_id", "tokens": {"$sum": "$usage.total_tokens"}}
    totals = db[MESSAGES].aggregate([{"$match": match}, {"$group": group}])
    return {total["_id"]: total["tokens"] for total in totals}


def make_chat(summary: dict, week_tokens: int) -> dict:
    user_id = summary["_id"]
    name = summary.get("name")
    if not name:
        telegram_id = user_id.split(":")[-1]
        name = f"Customer {telegram_id}"

    return {
        "user_id": user_id,
        "name": name,
        "last_text": summary.get("last_text", ""),
        "updated_at": format_time(summary["updated_at"]),
        "week_tokens": week_tokens,
    }


def make_search_query(search: str) -> dict:
    if not search:
        return {}

    # Escaped so that characters like ( or * are searched for as typed
    text = re.escape(search)
    name_match = {"name": {"$regex": text, "$options": "i"}}
    # An id looks like brand:telegram_id, and only the part after the colon may match
    id_match = {"_id": {"$regex": f"{text}[^:]*$"}}
    return {"$or": [name_match, id_match]}


def list_chats(db: Database, search: str) -> list:
    """Return one entry per matching customer, the latest conversation first."""
    query = make_search_query(search)
    found = db[CHATS].find(query).sort("updated_at", -1).limit(MAX_CHATS)
    summaries = list(found)
    user_ids = [summary["_id"] for summary in summaries]
    week_tokens = count_week_tokens(db, user_ids)
    return [make_chat(summary, week_tokens.get(summary["_id"], 0)) for summary in summaries]


def make_message(message: dict) -> dict:
    return {
        "id": str(message["_id"]),
        "sender": message["sender"],
        "text": message["text"],
        "image_url": message.get("image_url"),
        "usage": message.get("usage"),
        "has_steps": bool(message.get("trace_id")),
        "created_at": format_time(message["created_at"]),
    }


def find_trace_id(db: Database, message_id: str) -> str | None:
    if not ObjectId.is_valid(message_id):
        return None
    message = db[MESSAGES].find_one({"_id": ObjectId(message_id)}, {"trace_id": 1})
    if message is None:
        return None
    return message.get("trace_id")


def list_messages(db: Database, user_id: str, last_id: str) -> list:
    """Return a chat's latest messages, or only the recent ones when last_id is given."""
    query = {"user_id": user_id}
    if ObjectId.is_valid(last_id):
        last_time = ObjectId(last_id).generation_time
        since = last_time - timedelta(seconds=OVERLAP_SECONDS)
        query["_id"] = {"$gt": ObjectId.from_datetime(since)}

    newest_first = list(db[MESSAGES].find(query).sort("_id", -1).limit(MAX_MESSAGES))
    newest_first.reverse()
    return [make_message(message) for message in newest_first]
