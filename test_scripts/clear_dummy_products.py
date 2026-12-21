"""Remove the dummy products made by add_dummy_products.py.

Only rows with is_dummy = True are deleted, real products are left alone.

Usage:
    python test_scripts/clear_dummy_products.py <db_name>
"""
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from pymongo import MongoClient
from pymongo.errors import PyMongoError

ENV_PATH = Path(__file__).resolve().parent.parent / "src" / ".env"


def main() -> None:
    if len(sys.argv) < 2:
        print("Usage: python clear_dummy_products.py <db_name>")
        sys.exit(1)

    db_name = sys.argv[1]
    load_dotenv(ENV_PATH)
    uri = os.getenv("MONGO_URI")
    if not uri:
        print(f"MONGO_URI not found in {ENV_PATH}")
        sys.exit(1)

    client = MongoClient(uri, serverSelectionTimeoutMS=5000)
    products = client[db_name]["products"]

    result = products.delete_many({"is_dummy": True})
    print(f"Deleted {result.deleted_count} dummy products from '{db_name}.products'.")


if __name__ == "__main__":
    try:
        main()
    except PyMongoError as error:
        print(f"Database error: {error}")
        sys.exit(1)
