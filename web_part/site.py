import os
import re

from cryptography.fernet import Fernet
from dotenv import load_dotenv
from flask import Flask, make_response, redirect, render_template, request, session, url_for
from flask_wtf.csrf import CSRFProtect
from pymongo import MongoClient
from pymongo.collection import Collection
from pymongo.errors import DuplicateKeyError
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.wrappers import Response

load_dotenv()
app = Flask(__name__)

# Signs the session cookie, so a visitor cannot edit it to open another brand's dashboard
app.secret_key = os.getenv("FLASK_SECRET_KEY")
if not app.secret_key:
    raise RuntimeError("FLASK_SECRET_KEY is not set in web_part/.env")

# Rejects any POST that does not carry the token from our own form
csrf = CSRFProtect(app)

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

# Same names as SECRET_FIELDS in src/merchants.py, which the bot reads
RAZORPAY_FIELDS = ["razorpay_key_id", "razorpay_key_secret", "webhook_secret"]
SECRET_FIELDS = ["bot_token"] + RAZORPAY_FIELDS
# The shape BotFather gives: digits, a colon, then the secret part
BOT_TOKEN_PATTERN = re.compile(r"\d+:[A-Za-z0-9_-]{30,}")
SAVED_MESSAGES = {
    "bot_token": "Bot token saved.",
    "razorpay": "Razorpay credentials saved.",
}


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


def find_merchant_by_login(email: str, password: str) -> dict | None:
    """Return the merchant if the email and password match, else None."""
    merchant = get_merchants().find_one({"email": email})
    if merchant is None:
        return None
    if not check_password_hash(merchant["password_hash"], password):
        return None
    return merchant


def encrypt(text: str) -> str:
    # Same key as src/merchants.py; copied here because web_part cannot import from src
    key = os.getenv("MERCHANT_ENCRYPTION_KEY")
    if not key:
        raise RuntimeError("MERCHANT_ENCRYPTION_KEY is not set in web_part/.env")
    token = Fernet(key.encode()).encrypt(text.encode())
    return token.decode()


def save_secrets(merchant_id: str, secrets: dict) -> None:
    encrypted = {}
    for field, value in secrets.items():
        encrypted[field] = encrypt(value)
    get_merchants().update_one({"merchant_id": merchant_id}, {"$set": encrypted})


def find_logged_in_merchant() -> dict | None:
    merchant_id = session.get("merchant_id")
    if merchant_id is None:
        return None

    merchant = get_merchants().find_one({"merchant_id": merchant_id})
    if merchant is None:
        session.clear()
    return merchant


def render_private_page(template: str, merchant: dict, **values: object) -> Response:
    page = render_template(template, brand_name=merchant["brand_name"], **values)
    response = make_response(page)
    # Stops the Back button from showing the page after logout
    response.headers["Cache-Control"] = "no-store"
    return response


def render_settings(merchant: dict, error: str = "", message: str = "") -> Response:
    # Only yes/no goes to the page, so a secret is never sent back to the browser
    is_saved = {}
    for field in SECRET_FIELDS:
        is_saved[field] = bool(merchant.get(field))
    # webhook.py is hosted apart from this site, so its public address has to be configured
    webhook_base_url = os.getenv("WEBHOOK_BASE_URL", "").rstrip("/")
    webhook_url = f"{webhook_base_url}/razorpay/webhook/{merchant['merchant_id']}"

    return render_private_page(
        "settings.html",
        merchant,
        is_saved=is_saved,
        webhook_url=webhook_url,
        error=error,
        message=message,
    )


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


@app.route("/login", methods=["GET", "POST"])
def login() -> str | Response:
    if request.method == "GET":
        return render_template("login.html")

    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")

    merchant = find_merchant_by_login(email, password)
    if merchant is None:
        # One message for both cases, so nobody can find out which emails are registered
        return render_template("login.html", error="Wrong email or password.", email=email)

    session["merchant_id"] = merchant["merchant_id"]
    return redirect(url_for("show_dashboard"))


@app.route("/logout", methods=["POST"])
def logout() -> Response:
    session.clear()
    return redirect(url_for("login"))


@app.route("/dashboard")
def show_dashboard() -> Response:
    merchant = find_logged_in_merchant()
    if merchant is None:
        return redirect(url_for("login"))
    return render_private_page("dashboard.html", merchant)


@app.route("/settings")
def show_settings() -> Response:
    merchant = find_logged_in_merchant()
    if merchant is None:
        return redirect(url_for("login"))

    message = SAVED_MESSAGES.get(request.args.get("saved", ""), "")
    return render_settings(merchant, message=message)


@app.route("/settings/bot-token", methods=["POST"])
def save_bot_token() -> Response:
    merchant = find_logged_in_merchant()
    if merchant is None:
        return redirect(url_for("login"))

    bot_token = request.form.get("bot_token", "").strip()
    if not BOT_TOKEN_PATTERN.fullmatch(bot_token):
        return render_settings(merchant, error="That is not a valid bot token. Copy it from BotFather.")

    save_secrets(merchant["merchant_id"], {"bot_token": bot_token})
    return redirect(url_for("show_settings", saved="bot_token"))


@app.route("/settings/razorpay", methods=["POST"])
def save_razorpay() -> Response:
    merchant = find_logged_in_merchant()
    if merchant is None:
        return redirect(url_for("login"))

    # A blank box keeps the saved value, so only filled ones are written
    secrets = {}
    for field in RAZORPAY_FIELDS:
        value = request.form.get(field, "").strip()
        if value:
            secrets[field] = value

    if not secrets:
        return render_settings(merchant, error="Enter at least one Razorpay value.")

    save_secrets(merchant["merchant_id"], secrets)
    return redirect(url_for("show_settings", saved="razorpay"))


if __name__ == "__main__":
    # webhook.py uses port 5000 and langsmith_backend.py uses port 8000
    app.run(port=5001)
