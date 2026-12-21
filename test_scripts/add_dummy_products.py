"""Add dummy products to a brand's database.

Usage (from anywhere):
    python test_scripts/add_dummy_products.py <db_name> [count]

Example:
    python test_scripts/add_dummy_products.py my_brand_db 10
"""
import os
import random
import sys
from pathlib import Path

from dotenv import load_dotenv
from pymongo import MongoClient
from pymongo.errors import PyMongoError

ENV_PATH = Path(__file__).resolve().parent.parent / "src" / ".env"

KINDS = ["shoes", "t-shirt", "hoodie", "watch", "backpack", "sunglasses"]
ADJECTIVES = ["Classic", "Urban", "Sport", "Premium", "Casual", "Retro"]


def make_product(number: int) -> dict:
    kind = random.choice(KINDS)
    adjective = random.choice(ADJECTIVES)
    title = f"{adjective} {kind.title()} {number}"

    product = {
        "prod_id": f"D{number:03d}",
        "title": title,
        "handle": title.lower().replace(" ", "-"),
        "body_html": f"A dummy {adjective.lower()} {kind} for testing the bot.",
        "type": kind,
        "tags": [kind, adjective.lower(), "dummy"],
        "price": random.randrange(299, 4999, 100),
        "stock_available": random.randint(0, 20),
        "orders": random.randint(0, 50),
        "image_src": f"https://picsum.photos/seed/dummy{number}/400/400",
        # Lets clear_dummy_products.py remove only these rows
        "is_dummy": True,
    }
    return product


def load_mongo_uri() -> str:
    load_dotenv(ENV_PATH)
    uri = os.getenv("MONGO_URI")
    if not uri:
        print(f"MONGO_URI not found in {ENV_PATH}")
        sys.exit(1)
    return uri


def main() -> None:
    if len(sys.argv) < 2:
        print("Usage: python add_dummy_products.py <db_name> [count]")
        sys.exit(1)

    db_name = sys.argv[1]
    count = int(sys.argv[2]) if len(sys.argv) > 2 else 10

    client = MongoClient(load_mongo_uri(), serverSelectionTimeoutMS=5000)
    products = client[db_name]["products"]

    # Unique prod_id so re-running never creates two products with one id
    products.create_index("prod_id", unique=True)

    added = 0
    number = 1
    while added < count:
        product = make_product(number)
        number += 1
        already_there = products.find_one({"prod_id": product["prod_id"]}, {"_id": 1})
        if already_there is not None:
            continue
        products.insert_one(product)
        added += 1
        print(f"Added {product['prod_id']}: {product['title']} (Rs {product['price']})")

    print(f"Done. Added {added} products to '{db_name}.products'.")


if __name__ == "__main__":
    try:
        main()
    except PyMongoError as error:
        print(f"Database error: {error}")
        sys.exit(1)
