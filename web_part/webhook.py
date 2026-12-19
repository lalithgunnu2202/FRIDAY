from flask import Flask, request
from pymongo import MongoClient
from pymongo.collection import Collection
import os
import hmac
import hashlib
import urllib.error
import urllib.parse
import urllib.request
from dotenv import load_dotenv


load_dotenv()
app = Flask(__name__)

import json

# One client for the whole process: it keeps its own connection pool
mongo_client = MongoClient(os.getenv("MONGO_URI"), serverSelectionTimeoutMS=5000)


def get_collection(db_name:str,col_name:str)->Collection:
    db=mongo_client[db_name]
    collection=db[col_name] #collections are different for different user. i will manage them in my mongodb
    return collection


def is_valid_signature(raw_body: bytes, signature: str) -> bool:
    secret = os.getenv("RAZORPAY_WEBHOOK_SECRET")
    if not secret:
        print("ERROR: RAZORPAY_WEBHOOK_SECRET is not set.")
        return False

    if not signature:
        return False

    expected = hmac.new(secret.encode(), raw_body, hashlib.sha256).hexdigest()
    # compare_digest avoids leaking the match through timing
    return hmac.compare_digest(expected, signature)


def send_telegram_message(chat_id: str, text: str) -> bool:
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    if not token:
        print("ERROR: TELEGRAM_BOT_TOKEN is not set, cannot notify the user.")
        return False

    url = f"https://api.telegram.org/bot{token}/sendMessage"
    body = urllib.parse.urlencode({"chat_id": chat_id, "text": text}).encode()

    try:
        with urllib.request.urlopen(url, data=body, timeout=10) as reply:
            return reply.status == 200
    except (urllib.error.URLError, TimeoutError) as e:
        # Log only the error type: the URL in the message contains the bot token
        print(f"ERROR: Telegram notification failed: {type(e).__name__}")
        return False


def clear_pay_flow(user_id: str) -> None:
    # The bot keeps waiting for "paid" after the webhook confirms payment,
    # so the user's next message would be taken as that reply
    if not user_id:
        return

    memory = get_collection("Spes-AI", "short-term-memory")
    memory.update_one({"user_id": user_id}, {"$set": {"pay_flow_active": False}})


def notify_payment_received(order: dict) -> None:
    user_id = order.get("user_id")
    if not user_id:
        print(f"WARNING: Order {order.get('order_id')} has no user_id, cannot notify.")
        return

    text = (
        f"Payment received for order {order['order_id']} "
        f"(amount: {order.get('price')}). Thank you! Your order is confirmed."
    )
    sent = send_telegram_message(user_id, text)
    if not sent:
        print(f"WARNING: Could not notify user for order {order['order_id']}.")


def reduce_stock(prod_id: str) -> None:
    products = get_collection("Spes-AI", "products")
    # The stock filter keeps the count from going below zero
    result = products.update_one(
        {"prod_id": prod_id, "stock_available": {"$gt": 0}},
        {"$inc": {"stock_available": -1, "orders": 1}}
    )
    if result.matched_count == 0:
        print(f"WARNING: No stock left to reduce for product {prod_id}.")


@app.route("/razorpay/webhook", methods=["POST"])
def razorpay_webhook():
    # Must read the raw bytes: the signature is calculated on them exactly as sent
    raw_body = request.get_data()
    signature = request.headers.get("X-Razorpay-Signature", "")

    if not is_valid_signature(raw_body, signature):
        print("WARNING: Webhook rejected, invalid signature.")
        return "invalid signature", 400

    orders = get_collection("Spes-AI", "Orders")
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
        order = orders.find_one_and_update(
            {"order_id": order_id, "payment_status": 0, "cancelled": {"$ne": 1}},
            {"$set": {"payment_status": 1}}
        )
        if order is None:
            print("WARNING: Order not found or already paid, nothing updated.")
            return "ok", 200

        print("Database updated successfully.")
        reduce_stock(order.get("prod_id"))
        clear_pay_flow(order.get("user_id"))
        notify_payment_received(order)

    return "ok", 200

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)