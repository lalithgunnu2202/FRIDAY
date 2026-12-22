import re
from datetime import datetime, timedelta, timezone

from bson import ObjectId
from pymongo.database import Database
from pymongo.errors import PyMongoError

# Same collection names and fields as save_message in src/dependencies.py, which the bot uses
MESSAGES = "chat-messages"
CHATS = "chats"
PREVIEW_LENGTH = 80
MAX_CHATS = 100
MAX_MESSAGES = 100
MAX_SEARCH_LENGTH = 50
# The bot, webhook and site make their own ids, so a newer message can get a smaller id.
# Each check reads this far back again, and the browser skips what it already shows
OVERLAP_SECONDS = 30


def create_indexes(db: Database) -> None:
    db[MESSAGES].create_index([("user_id", 1), ("_id", 1)])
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


def format_time(saved_time: datetime) -> str:
    # MongoDB returns UTC without saying so, and the browser needs to be told
    return saved_time.replace(tzinfo=timezone.utc).isoformat()


def make_chat(summary: dict) -> dict:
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
    return [make_chat(summary) for summary in found]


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
