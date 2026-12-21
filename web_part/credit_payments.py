import secrets
import time
from datetime import datetime, timedelta, timezone

import razorpay
from pymongo.database import Database

PRICE_PER_CREDIT = 10
MAX_CREDITS = 10000
# Razorpay rejects expire_by less than 15 minutes ahead
LINK_EXPIRY_MINUTES = 16
HISTORY_LIMIT = 20
IST = timezone(timedelta(hours=5, minutes=30))


def read_quantity(text: str) -> int | None:
    """Return the number of credits typed in the form, or None if it is not allowed."""
    if not (text.isascii() and text.isdigit()):
        return None
    quantity = int(text)
    if quantity < 1 or quantity > MAX_CREDITS:
        return None
    return quantity


def create_transaction(platform_db: Database, merchant_id: str, credits: int) -> dict:
    now = int(time.time())
    transaction = {
        "transaction_id": f"CRD{secrets.token_hex(6)}",
        "merchant_id": merchant_id,
        "credits": credits,
        # Worked out here, so a changed amount from the browser is never used
        "amount": credits * PRICE_PER_CREDIT,
        "status": "pending",
        "created_at": now,
        "expires_at": now + LINK_EXPIRY_MINUTES * 60,
    }
    platform_db["credit_transactions"].insert_one(transaction)
    return transaction


def create_payment_link(client: razorpay.Client, transaction: dict, return_url: str) -> str:
    """Return the address of the Razorpay page where this transaction is paid."""
    payment_link = client.payment_link.create({
        "amount": transaction["amount"] * 100,
        "currency": "INR",
        "accept_partial": False,
        "expire_by": transaction["expires_at"],
        "reference_id": transaction["transaction_id"],
        "description": f"{transaction['credits']} F.R.I.D.A.Y. credits",
        # The webhook reads this to find the transaction
        "notes": {"credit_txn_id": transaction["transaction_id"]},
        "callback_url": return_url,
        "callback_method": "get",
    })
    return payment_link["short_url"]


def mark_failed(platform_db: Database, transaction_id: str) -> None:
    # Only a pending one, so a late failure event cannot undo a success
    platform_db["credit_transactions"].update_one(
        {"transaction_id": transaction_id, "status": "pending"},
        {"$set": {"status": "failed"}},
    )


def add_paid_credits(platform_db: Database, transaction: dict) -> None:
    merchants = platform_db["merchants"]
    merchant_id = transaction["merchant_id"]
    transaction_id = transaction["transaction_id"]

    # Adding the credits and remembering the transaction happen in one update,
    # so a repeated webhook event cannot add them twice
    merchants.update_one(
        {"merchant_id": merchant_id, "paid_transactions": {"$ne": transaction_id}},
        {
            "$inc": {"credits": transaction["credits"]},
            "$push": {"paid_transactions": transaction_id},
        },
    )
    # A suspended merchant stays suspended
    merchants.update_one(
        {"merchant_id": merchant_id, "status": "out_of_credits", "credits": {"$gt": 0}},
        {"$set": {"status": "active"}},
    )
    platform_db["credit_transactions"].update_one(
        {"transaction_id": transaction_id},
        {"$set": {"status": "successful"}},
    )


def handle_event(platform_db: Database, event: str, payment: dict) -> None:
    """Update a credit transaction from a Razorpay event whose signature is already checked."""
    transaction_id = payment["notes"]["credit_txn_id"]
    transaction = platform_db["credit_transactions"].find_one({"transaction_id": transaction_id})
    if transaction is None:
        print(f"WARNING: Unknown credit transaction {transaction_id}.")
        return

    if event == "payment.failed":
        mark_failed(platform_db, transaction_id)
    elif event in ["payment.captured", "payment_link.paid"]:
        if payment.get("amount") != transaction["amount"] * 100:
            print(f"WARNING: Wrong amount paid for {transaction_id}, no credits added.")
            return
        add_paid_credits(platform_db, transaction)


def describe_status(transaction: dict) -> str:
    # An unpaid link stops working at expires_at, and Razorpay sends no payment event for it
    if transaction["status"] == "pending" and transaction["expires_at"] <= time.time():
        return "not completed"
    return transaction["status"]


def list_transactions(platform_db: Database, merchant_id: str) -> list:
    """Return the brand's latest transactions, newest first, ready to show."""
    found = platform_db["credit_transactions"].find({"merchant_id": merchant_id})
    newest = found.sort("created_at", -1).limit(HISTORY_LIMIT)

    transactions = []
    for transaction in newest:
        created = datetime.fromtimestamp(transaction["created_at"], tz=IST)
        transactions.append({
            "transaction_id": transaction["transaction_id"],
            "date": created.strftime("%d %b %Y, %I:%M %p"),
            "credits": transaction["credits"],
            "amount": transaction["amount"],
            "status": describe_status(transaction),
        })
    return transactions
