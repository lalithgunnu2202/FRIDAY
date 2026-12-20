import os
from typing import Optional

from cryptography.fernet import Fernet

from dependencies import PLATFORM_DB, get_collection, no_trace

SECRET_FIELDS = ["bot_token", "razorpay_key_id", "razorpay_key_secret", "webhook_secret"]
STATUS_ACTIVE = "active"
STATUS_OUT_OF_CREDITS = "out_of_credits"


def get_fernet() -> Fernet:
    key = os.getenv("MERCHANT_ENCRYPTION_KEY")
    if not key:
        raise RuntimeError("MERCHANT_ENCRYPTION_KEY is not set in .env")
    return Fernet(key.encode())


def encrypt(text: str) -> str:
    token = get_fernet().encrypt(text.encode())
    return token.decode()


def decrypt(token: str) -> str:
    text = get_fernet().decrypt(token.encode())
    return text.decode()


@no_trace
def get_merchant(merchant_id: str) -> Optional[dict]:
    merchants = get_collection(PLATFORM_DB, "merchants")
    return merchants.find_one({"merchant_id": merchant_id}, {"_id": 0})


@no_trace
def list_merchants() -> list:
    merchants = get_collection(PLATFORM_DB, "merchants")
    return list(merchants.find({}, {"_id": 0}))


def read_secret(merchant: dict, field: str) -> str:
    return decrypt(merchant[field])


def can_serve(merchant_id: str) -> bool:
    merchant = get_merchant(merchant_id)
    if merchant is None:
        return False
    if merchant.get("status") != STATUS_ACTIVE:
        return False
    return merchant.get("credits", 0) > 0


@no_trace
def use_credits(merchant_id: str, tokens: int) -> None:
    if tokens <= 0:
        return

    per_1k = float(os.getenv("CREDITS_PER_1K_TOKENS", "1"))
    cost = tokens / 1000 * per_1k

    merchants = get_collection(PLATFORM_DB, "merchants")
    # One atomic update, so two chats at the same time cannot lose a deduction
    after = merchants.find_one_and_update(
        {"merchant_id": merchant_id},
        {"$inc": {"credits": -cost}},
        return_document=True,
    )
    if after is None:
        print(f"WARNING: Cannot charge unknown merchant {merchant_id}.")
        return

    if after["credits"] <= 0:
        merchants.update_one(
            {"merchant_id": merchant_id, "status": STATUS_ACTIVE},
            {"$set": {"status": STATUS_OUT_OF_CREDITS}},
        )


@no_trace
def add_credits(merchant_id: str, amount: float) -> Optional[float]:
    merchants = get_collection(PLATFORM_DB, "merchants")
    after = merchants.find_one_and_update(
        {"merchant_id": merchant_id},
        {"$inc": {"credits": amount}},
        return_document=True,
    )
    if after is None:
        return None

    # Only an out-of-credits merchant is reactivated, a suspended one stays suspended
    if after["credits"] > 0:
        merchants.update_one(
            {"merchant_id": merchant_id, "status": STATUS_OUT_OF_CREDITS},
            {"$set": {"status": STATUS_ACTIVE}},
        )
    return after["credits"]
