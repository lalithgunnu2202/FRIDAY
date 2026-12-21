from flask import Flask, request
from pymongo import MongoClient
from pymongo.collection import Collection
import os
import hmac
import hashlib
import urllib.error
import urllib.parse
import urllib.request
from cryptography.fernet import Fernet
from dotenv import load_dotenv

import credit_payments


load_dotenv()
app = Flask(__name__)

import json

# One client for the whole process: it keeps its own connection pool
mongo_client = MongoClient(os.getenv("MONGO_URI"), serverSelectionTimeoutMS=5000)

# Holds the merchants collection, same as PLATFORM_DB in src/dependencies.py
PLATFORM_DB = "Spes-AI"


def get_collection(db_name:str,col_name:str)->Collection:
    db=mongo_client[db_name]
    collection=db[col_name] #collections are different for different user. i will manage them in my mongodb
    return collection


def decrypt(token: str) -> str:
    # Same key as src/merchants.py; copied here because web_part cannot import from src
    key = os.getenv("MERCHANT_ENCRYPTION_KEY")
    if not key:
        raise RuntimeError("MERCHANT_ENCRYPTION_KEY is not set in web_part/.env")
    text = Fernet(key.encode()).decrypt(token.encode())
    return text.decode()


def is_valid_signature(raw_body: bytes, signature: str, secret: str) -> bool:
    if not signature:
        return False

    expected = hmac.new(secret.encode(), raw_body, hashlib.sha256).hexdigest()
    # compare_digest avoids leaking the match through timing
    return hmac.compare_digest(expected, signature)


def send_telegram_message(token: str, chat_id: str, text: str) -> bool:
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    body = urllib.parse.urlencode({"chat_id": chat_id, "text": text}).encode()

    try:
        with urllib.request.urlopen(url, data=body, timeout=10) as reply:
            return reply.status == 200
    except (urllib.error.URLError, TimeoutError) as e:
        # Log only the error type: the URL in the message contains the bot token
        print(f"ERROR: Telegram notification failed: {type(e).__name__}")
        return False


def clear_pay_flow(db_name: str, user_id: str) -> None:
    # The bot keeps waiting for "paid" after the webhook confirms payment,
    # so the user's next message would be taken as that reply
    if not user_id:
        return

    memory = get_collection(db_name, "short-term-memory")
    memory.update_one({"user_id": user_id}, {"$set": {"pay_flow_active": False}})


def notify_payment_received(order: dict, bot_token: str) -> None:
    chat_id = order.get("chat_id")
    if not chat_id:
        print(f"WARNING: Order {order.get('order_id')} has no chat_id, cannot notify.")
        return

    text = (
        f"Payment received for order {order['order_id']} "
        f"(amount: {order.get('price')}). Thank you! Your order is confirmed."
    )
    sent = send_telegram_message(bot_token, chat_id, text)
    if not sent:
        print(f"WARNING: Could not notify user for order {order['order_id']}.")


def reduce_stock(db_name: str, prod_id: str) -> None:
    products = get_collection(db_name, "products")
    # The stock filter keeps the count from going below zero
    result = products.update_one(
        {"prod_id": prod_id, "stock_available": {"$gt": 0}},
        {"$inc": {"stock_available": -1, "orders": 1}}
    )
    if result.matched_count == 0:
        print(f"WARNING: No stock left to reduce for product {prod_id}.")


@app.route("/razorpay/webhook/<merchant_id>", methods=["POST"])
def razorpay_webhook(merchant_id: str):
    merchants = get_collection(PLATFORM_DB, "merchants")
    merchant = merchants.find_one({"merchant_id": merchant_id})
    if merchant is None:
        print("WARNING: Webhook for an unknown merchant.")
        return "unknown merchant", 404

    # Must read the raw bytes: the signature is calculated on them exactly as sent
    raw_body = request.get_data()
    signature = request.headers.get("X-Razorpay-Signature", "")
    secret = decrypt(merchant["webhook_secret"])

    if not is_valid_signature(raw_body, signature, secret):
        print("WARNING: Webhook rejected, invalid signature.")
        return "invalid signature", 400

    db_name = merchant["db_name"]
    orders = get_collection(db_name, "Orders")
    payload = json.loads(raw_body)

    # Log only the event type: the payload holds contact, email and card/UPI details
    event = payload.get("event")
    print("EVENT TYPE:", event)

    if event == "payment.captured":
        # 2. Use .get() to safely chain down the dictionary without crashing
        inner_payload = payload.get("payload", {})
        payment_link = inner_payload.get("payment", {})
        entity = payment_link.get("entity", {})
        notes=entity.get("notes",{})
        order_id=notes.get("order_id")

        if not order_id:
            print("WARNING: Could not find order_id in this payload.")
            return "ok", 200

        print("Order ID:", order_id)
        
        # Only match unpaid orders, so a repeated event does not notify twice.
        # Returns the order as it was before the update, or None.
        # Orders are read from this merchant's own database, so another merchant's order cannot match
        order = orders.find_one_and_update(
            {"order_id": order_id, "payment_status": 0, "cancelled": {"$ne": 1}},
            {"$set": {"payment_status": 1}}
        )
        if order is None:
            print("WARNING: Order not found or already paid, nothing updated.")
            return "ok", 200

        print("Database updated successfully.")
        reduce_stock(db_name, order.get("prod_id"))
        clear_pay_flow(db_name, order.get("user_id"))
        bot_token = decrypt(merchant["bot_token"])
        notify_payment_received(order, bot_token)

    return "ok", 200


def credits_webhook():
    """Handle Razorpay events for credit purchases."""
    # Must read the raw bytes: the signature is calculated on them exactly as sent
    raw_body = request.get_data()
    signature = request.headers.get("X-Razorpay-Signature", "")

    if not is_valid_signature(raw_body, signature, os.getenv("CREDITS_WEBHOOK_SECRET")):
        print("WARNING: Credits webhook rejected, invalid signature.")
        return "invalid signature", 400

    payload = json.loads(raw_body)
    event = payload.get("event")
    print("CREDITS EVENT TYPE:", event)

    payment = payload.get("payload", {}).get("payment", {}).get("entity", {})
    # Razorpay sends an empty list when a payment has no notes
    notes = payment.get("notes") or {}
    if "credit_txn_id" in notes:
        credit_payments.handle_event(mongo_client[PLATFORM_DB], event, payment)
    return "ok", 200


def add_credits_route(url: str) -> None:
    """Make this server answer at the path of the credits webhook URL from .env."""
    path = urllib.parse.urlparse(url).path
    if not url.startswith("https://") or len(path) < 2:
        raise RuntimeError("CREDITS_WEBHOOK_URL must be a full address, like https://your-domain.com/your/path")
    if not os.getenv("CREDITS_WEBHOOK_SECRET"):
        raise RuntimeError("CREDITS_WEBHOOK_SECRET is not set in web_part/.env")
    app.add_url_rule(path, view_func=credits_webhook, methods=["POST"])


credits_webhook_url = os.getenv("CREDITS_WEBHOOK_URL", "").strip()
if credits_webhook_url:
    add_credits_route(credits_webhook_url)
else:
    print("WARNING: CREDITS_WEBHOOK_URL is not set in web_part/.env")


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)