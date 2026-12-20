"""Add credits to a merchant and reactivate them if they ran out. Run from the repo root:

    .venv\\Scripts\\python.exe scripts\\add_credits.py acme 500
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from merchants import add_credits


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("merchant_id")
    parser.add_argument("amount", type=float)
    args = parser.parse_args()

    balance = add_credits(args.merchant_id, args.amount)
    if balance is None:
        print(f"Merchant {args.merchant_id} not found.")
        return
    print(f"{args.merchant_id} now has {balance} credits.")


if __name__ == "__main__":
    main()
