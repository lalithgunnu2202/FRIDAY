"""Create or update a merchant. Run from the repo root:

    .venv\\Scripts\\python.exe scripts\\add_merchant.py acme --db-name Spes-AI --credits 500

Secrets are typed at the prompt so they stay out of shell history.
"""
import argparse
import getpass
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from dependencies import PLATFORM_DB, get_collection
from merchants import SECRET_FIELDS, STATUS_ACTIVE, encrypt

MERCHANT_ID_PATTERN = re.compile(r"[a-z0-9_-]+")
DB_NAME_PATTERN = re.compile(r"[A-Za-z0-9_-]+")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("merchant_id")
    parser.add_argument("--db-name", required=True, help="database holding this merchant's products, orders and memory")
    parser.add_argument("--credits", type=float, default=0)
    args = parser.parse_args()

    # No ":" allowed, it separates the merchant from the customer in user_id
    if not MERCHANT_ID_PATTERN.fullmatch(args.merchant_id):
        print("merchant_id may only use a-z, 0-9, _ and -")
        return

    if not DB_NAME_PATTERN.fullmatch(args.db_name):
        print("db-name may only use letters, digits, _ and -")
        return

    doc = {"merchant_id": args.merchant_id, "db_name": args.db_name}
    for field in SECRET_FIELDS:
        value = getpass.getpass(f"{field}: ").strip()
        if not value:
            print(f"{field} is empty, nothing saved.")
            return
        doc[field] = encrypt(value)

    merchants = get_collection(PLATFORM_DB, "merchants")
    merchants.create_index("merchant_id", unique=True)

    # Credits are only set on the first save, so re-running does not reset a balance
    merchants.update_one(
        {"merchant_id": args.merchant_id},
        {"$set": doc, "$setOnInsert": {"credits": args.credits, "status": STATUS_ACTIVE}},
        upsert=True,
    )
    print(f"Saved merchant {args.merchant_id}.")
    print(f"Webhook URL to give them: /razorpay/webhook/{args.merchant_id}")


if __name__ == "__main__":
    main()
