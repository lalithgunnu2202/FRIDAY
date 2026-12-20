"""One-time move of existing single-merchant orders and memory to one merchant. Run from the repo root:

    .venv\\Scripts\\python.exe scripts\\migrate_to_multitenant.py acme

The merchant must already exist (see add_merchant.py) with the db_name that holds
the current data. Products are not touched, they stay where they are.
Safe to run twice: only documents that do not have a merchant yet are changed.
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from dependencies import make_user_id, merchant_collection
from merchants import get_merchant


def move_orders(merchant_id: str) -> int:
    orders = merchant_collection(merchant_id, "Orders")
    # Bare reserved order ids have no user_id and are skipped
    old_orders = list(orders.find({"merchant_id": {"$exists": False}, "user_id": {"$exists": True}}))
    for order in old_orders:
        telegram_id = order["user_id"]
        orders.update_one(
            {"_id": order["_id"]},
            {"$set": {
                "merchant_id": merchant_id,
                "chat_id": telegram_id,
                "user_id": make_user_id(merchant_id, telegram_id),
            }},
        )
    return len(old_orders)


def move_memory(merchant_id: str) -> int:
    memory = merchant_collection(merchant_id, "short-term-memory")
    # Old ids are plain Telegram ids, new ones always contain a colon
    old_rows = list(memory.find({"user_id": {"$not": {"$regex": ":"}}}))
    for row in old_rows:
        memory.update_one(
            {"_id": row["_id"]},
            # Flows are cleared because their paused graphs stay under the old id
            {"$set": {
                "user_id": make_user_id(merchant_id, row["user_id"]),
                "buy_flow_active": False,
                "pay_flow_active": False,
            }},
        )
    return len(old_rows)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("merchant_id")
    args = parser.parse_args()

    if get_merchant(args.merchant_id) is None:
        print(f"Merchant {args.merchant_id} does not exist. Run add_merchant.py first.")
        return

    print(f"orders updated: {move_orders(args.merchant_id)}")
    print(f"memory rows updated: {move_memory(args.merchant_id)}")
    print("Paused buy/pay flows from before the move are dropped, customers just start again.")


if __name__ == "__main__":
    main()
