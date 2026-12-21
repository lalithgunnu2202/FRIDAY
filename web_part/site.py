import os
import re

from dotenv import load_dotenv
from flask import Flask, redirect, render_template, request, session, url_for
from pymongo import MongoClient
from pymongo.collection import Collection
from pymongo.errors import DuplicateKeyError
from werkzeug.security import generate_password_hash
from werkzeug.wrappers import Response

load_dotenv()
app = Flask(__name__)

# Signs the session cookie, so a visitor cannot edit it to open another brand's dashboard
app.secret_key = os.getenv("FLASK_SECRET_KEY")
if not app.secret_key:
    raise RuntimeError("FLASK_SECRET_KEY is not set in web_part/.env")

# One client for the whole process: it keeps its own connection pool
mongo_client = MongoClient(os.getenv("MONGO_URI"), serverSelectionTimeoutMS=5000)

# Holds the merchants collection, same as PLATFORM_DB in src/dependencies.py
PLATFORM_DB = "Spes-AI"
STARTING_CREDITS = 5
MIN_PASSWORD_LENGTH = 8

# No ":" allowed, it separates the merchant from the customer in user_id
BRAND_ID_PATTERN = re.compile(r"[a-z0-9_-]{3,30}")
EMAIL_PATTERN = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s]+")
# A brand ID becomes a database name, so it must not point at MongoDB's own or ours
RESERVED_DB_NAMES = ["admin", "local", "config", PLATFORM_DB.lower()]


def get_merchants() -> Collection:
    return mongo_client[PLATFORM_DB]["merchants"]


def check_signup(email: str, password: str, brand_name: str, brand_id: str) -> str:
    """Return what is wrong with the form, or an empty string if nothing is."""
    if not EMAIL_PATTERN.fullmatch(email):
        return "Enter a valid email address."
    if len(password) < MIN_PASSWORD_LENGTH:
        return f"Password needs at least {MIN_PASSWORD_LENGTH} characters."
    if not brand_name:
        return "Enter your brand name."
    if not BRAND_ID_PATTERN.fullmatch(brand_id):
        return "Brand ID needs 3 to 30 characters: a-z, 0-9, _ or -."
    return ""


def is_brand_id_taken(brand_id: str) -> bool:
    merchants = get_merchants()
    if merchants.find_one({"merchant_id": brand_id}) is not None:
        return True

    # Sharing a database would show this brand another brand's products and orders.
    # A merchant with no data yet has no database, so both lists are needed
    used_names = RESERVED_DB_NAMES + merchants.distinct("db_name") + mongo_client.list_database_names()
    lower_names = [name.lower() for name in used_names]
    return brand_id in lower_names


def save_merchant(email: str, password: str, brand_name: str, brand_id: str) -> str:
    """Add the new merchant. Return an error message, or an empty string on success."""
    merchants = get_merchants()
    merchants.create_index("merchant_id", unique=True)
    # sparse: merchants added by scripts/add_merchant.py have no email
    merchants.create_index("email", unique=True, sparse=True)

    if merchants.find_one({"email": email}) is not None:
        return "That email is already registered."
    if is_brand_id_taken(brand_id):
        return "That brand ID is taken."

    merchant = {
        "merchant_id": brand_id,
        "brand_name": brand_name,
        "email": email,
        "password_hash": generate_password_hash(password),
        "db_name": brand_id,
        "credits": STARTING_CREDITS,
        "status": "active",
    }
    try:
        merchants.insert_one(merchant)
    except DuplicateKeyError:
        # Someone else signed up with the same details between the checks and the insert
        return "That email or brand ID was just taken."
    return ""


@app.route("/")
def show_landing_page() -> str:
    return render_template("landing.html")


@app.route("/signup", methods=["GET", "POST"])
def signup() -> str | Response:
    if request.method == "GET":
        return render_template("signup.html")

    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")
    brand_name = request.form.get("brand_name", "").strip()
    brand_id = request.form.get("brand_id", "").strip()

    error = check_signup(email, password, brand_name, brand_id)
    if not error:
        error = save_merchant(email, password, brand_name, brand_id)

    if error:
        # The password is left out so it is never written back into the page
        return render_template(
            "signup.html", error=error, email=email, brand_name=brand_name, brand_id=brand_id
        )

    session["merchant_id"] = brand_id
    # Redirecting stops a page refresh from sending the form again
    return redirect(url_for("show_dashboard"))


@app.route("/dashboard")
def show_dashboard() -> str | Response:
    merchant_id = session.get("merchant_id")
    if merchant_id is None:
        return redirect(url_for("signup"))

    merchant = get_merchants().find_one({"merchant_id": merchant_id})
    if merchant is None:
        session.clear()
        return redirect(url_for("signup"))

    return render_template("dashboard.html", brand_name=merchant["brand_name"])


if __name__ == "__main__":
    # webhook.py uses port 5000 and langsmith_backend.py uses port 8000
    app.run(port=5001)
