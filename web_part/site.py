import os
import re

import razorpay
import requests
from bson import ObjectId
from cryptography.fernet import Fernet, InvalidToken
from dotenv import load_dotenv
from flask import Flask, jsonify, make_response, redirect, render_template, request, session, url_for
from flask_wtf.csrf import CSRFProtect
from pymongo import MongoClient
from pymongo.collection import Collection
from pymongo.errors import DuplicateKeyError
from werkzeug.exceptions import RequestEntityTooLarge
from werkzeug.security import check_password_hash, generate_password_hash
from werkzeug.wrappers import Response

import catalog
import chats
import credit_payments
import orders
import traces
from notify import send_telegram_message

load_dotenv()
app = Flask(__name__)

# Signs the session cookie, so a visitor cannot edit it to open another brand's dashboard
app.secret_key = os.getenv("FLASK_SECRET_KEY")
if not app.secret_key:
    raise RuntimeError("FLASK_SECRET_KEY is not set in web_part/.env")

# Rejects bigger uploads before they are read into memory
app.config["MAX_CONTENT_LENGTH"] = catalog.MAX_FILE_MB * 1024 * 1024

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
# A brand ID becomes a database name, so it must not point at MongoDB's own or ours.
# "credits" is also taken: /razorpay/webhook/credits receives credit payments
RESERVED_DB_NAMES = ["admin", "local", "config", "credits", PLATFORM_DB.lower()]

# Same names as SECRET_FIELDS in src/merchants.py, which the bot reads
RAZORPAY_FIELDS = ["razorpay_key_id", "razorpay_key_secret", "webhook_secret"]
SECRET_FIELDS = ["bot_token"] + RAZORPAY_FIELDS
# The shape BotFather gives: digits, a colon, then the secret part
BOT_TOKEN_PATTERN = re.compile(r"\d+:[A-Za-z0-9_-]{30,}")
SAVED_MESSAGES = {
    "bot_token": "Bot token saved.",
    "razorpay": "Razorpay credentials saved.",
}
ORDER_MESSAGES = {
    "notified": "Saved and the customer was notified.",
}
ORDER_ERRORS = {
    "not_notified": "Saved, but the customer could not be notified. Please contact them yourself.",
    "not_changed": "Nothing was changed. The order may have been updated already.",
    "too_long": f"Courier name and tracking number can be up to {orders.MAX_TRACKING_LENGTH} characters.",
}
LOGIN_AGAIN = "You are logged out. Reload the page and log in again."
PRODUCT_MISSING = "That product no longer exists."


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


def decrypt(token: str) -> str:
    key = os.getenv("MERCHANT_ENCRYPTION_KEY")
    if not key:
        raise RuntimeError("MERCHANT_ENCRYPTION_KEY is not set in web_part/.env")
    text = Fernet(key.encode()).decrypt(token.encode())
    return text.decode()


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


def render_credits(merchant: dict, error: str = "") -> Response:
    platform_db = mongo_client[PLATFORM_DB]
    transactions = credit_payments.list_transactions(platform_db, merchant["merchant_id"])

    # Razorpay sends the buyer back with ?txn= after paying
    returned_id = request.args.get("txn")
    returned = None
    for transaction in transactions:
        if transaction["transaction_id"] == returned_id:
            returned = transaction

    message = ""
    is_waiting = False
    if returned and returned["status"] == "successful":
        message = f"Payment successful. {returned['credits']} credits added."
    elif returned and returned["status"] == "pending":
        message = "Waiting for Razorpay to confirm your payment..."
        is_waiting = True
    elif transactions and transactions[0]["status"] == "failed" and not error:
        error = "Your last payment failed. No credits were added."

    # The last reply can cost more than what was left, so the balance can be below zero
    credits = merchant.get("credits", 0)
    return render_private_page(
        "credits.html",
        merchant,
        credits=credits,
        status=merchant.get("status", ""),
        price_per_credit=credit_payments.PRICE_PER_CREDIT,
        max_credits=credit_payments.MAX_CREDITS,
        transactions=transactions,
        error=error,
        message=message,
        is_waiting=is_waiting,
    )


def get_payment_client() -> razorpay.Client | None:
    """Return the client for the account that receives credit money, or None if it is not set up."""
    # Our own account from .env. Customer orders use each brand's keys from MongoDB
    key_id = os.getenv("TEST_API_KEY")
    key_secret = os.getenv("TEST_SECRET")
    if not key_id or not key_secret:
        print("ERROR: TEST_API_KEY or TEST_SECRET is not set in web_part/.env")
        return None
    return razorpay.Client(auth=(key_id, key_secret))


@app.route("/credits")
def show_credits() -> Response:
    merchant = find_logged_in_merchant()
    if merchant is None:
        return redirect(url_for("login"))
    return render_credits(merchant)


@app.route("/credits/buy", methods=["POST"])
def buy_credits() -> Response:
    merchant = find_logged_in_merchant()
    if merchant is None:
        return redirect(url_for("login"))

    quantity = credit_payments.read_quantity(request.form.get("credits", "").strip())
    if quantity is None:
        error = f"Enter a whole number of credits from 1 to {credit_payments.MAX_CREDITS}."
        return render_credits(merchant, error=error)

    client = get_payment_client()
    if client is None:
        return render_credits(merchant, error="Payments are not set up yet. Please try again later.")

    platform_db = mongo_client[PLATFORM_DB]
    transaction = credit_payments.create_transaction(platform_db, merchant["merchant_id"], quantity)
    return_url = url_for("show_credits", txn=transaction["transaction_id"], _external=True)

    try:
        payment_url = credit_payments.create_payment_link(client, transaction, return_url)
    except (
        razorpay.errors.BadRequestError,
        razorpay.errors.ServerError,
        razorpay.errors.GatewayError,
        requests.exceptions.RequestException,
    ) as e:
        print(f"ERROR: Could not create a credit payment link: {e}")
        credit_payments.mark_failed(platform_db, transaction["transaction_id"])
        return render_credits(merchant, error="Could not start the payment. Please try again.")

    return redirect(payment_url)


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


def get_products(merchant: dict) -> Collection:
    # The database comes from the logged-in merchant, never from the request
    return mongo_client[merchant["db_name"]]["products"]


def find_product(products: Collection, product_id: str) -> dict | None:
    if not ObjectId.is_valid(product_id):
        return None
    return products.find_one({"_id": ObjectId(product_id)})


def read_table_values(merchant: dict) -> dict:
    """Return what catalog_table.html needs for the page named in the address."""
    page_number = request.args.get("page", 1, type=int)
    products, page, total_pages, total = catalog.list_page(get_products(merchant), page_number)
    return {
        "products": products,
        "page": page,
        "total_pages": total_pages,
        "total": total,
        "to_values": catalog.product_to_values,
    }


def render_catalog(merchant: dict, **values: object) -> Response:
    table_values = read_table_values(merchant)
    return render_private_page("catalog.html", merchant, limits=catalog, **table_values, **values)


def render_table(merchant: dict) -> Response:
    return render_private_page("catalog_table.html", merchant, **read_table_values(merchant))


@app.route("/catalog")
def show_catalog() -> Response:
    merchant = find_logged_in_merchant()
    if merchant is None:
        return redirect(url_for("login"))
    return render_catalog(merchant)


@app.route("/catalog/download")
def download_catalog() -> Response | tuple[str, int]:
    merchant = find_logged_in_merchant()
    if merchant is None:
        return redirect(url_for("login"))

    file_format = request.args.get("format", "csv")
    if file_format not in catalog.DOWNLOAD_TYPES:
        return "Choose csv or xlsx.", 400

    rows = catalog.list_export_rows(get_products(merchant))
    if file_format == "xlsx":
        data = catalog.make_xlsx(rows)
    else:
        data = catalog.make_csv(rows)

    # merchant_id only has a-z, 0-9, _ and -, so it is safe in a file name
    filename = f"{merchant['merchant_id']}-catalog.{file_format}"
    response = Response(data, mimetype=catalog.DOWNLOAD_TYPES[file_format])
    response.headers["Content-Disposition"] = f'attachment; filename="{filename}"'
    # A copy of the catalog should not be kept by shared browsers or proxies
    response.headers["Cache-Control"] = "no-store"
    return response


# The routes below are called by static/catalog.js, so they answer with
# the new table or with a short error text instead of redirecting
@app.route("/catalog/table")
def show_table() -> Response | tuple[str, int]:
    merchant = find_logged_in_merchant()
    if merchant is None:
        return LOGIN_AGAIN, 401
    return render_table(merchant)


@app.route("/catalog/upload", methods=["POST"])
def upload_catalog() -> Response:
    merchant = find_logged_in_merchant()
    if merchant is None:
        return redirect(url_for("login"))

    file = request.files.get("catalog_file")
    if file is None or not file.filename:
        return render_catalog(merchant, error="Choose a .csv or .xlsx file.")

    records, error = catalog.read_catalog_file(file.filename, file.read())
    if error:
        return render_catalog(merchant, error=error)

    added, skipped = catalog.import_products(get_products(merchant), records)
    message = f"{added} products added, {len(skipped)} skipped."
    return render_catalog(merchant, message=message, skipped=skipped)


@app.route("/catalog/new", methods=["POST"])
def new_product() -> Response | tuple[str, int]:
    merchant = find_logged_in_merchant()
    if merchant is None:
        return LOGIN_AGAIN, 401

    values = request.form.to_dict()
    error = catalog.add_product(get_products(merchant), values)
    if error:
        return error, 422
    return render_table(merchant)


@app.route("/catalog/<product_id>/edit", methods=["POST"])
def edit_product(product_id: str) -> Response | tuple[str, int]:
    merchant = find_logged_in_merchant()
    if merchant is None:
        return LOGIN_AGAIN, 401

    products = get_products(merchant)
    product = find_product(products, product_id)
    if product is None:
        return PRODUCT_MISSING, 404

    values = request.form.to_dict()
    # Orders point at prod_id, so it cannot change after the product is created
    values["prod_id"] = str(product.get("prod_id", ""))
    changes, error = catalog.build_product(values)
    if error:
        return error, 422

    products.update_one({"_id": product["_id"]}, {"$set": changes})
    return render_table(merchant)


@app.route("/catalog/<product_id>/delete", methods=["POST"])
def delete_product(product_id: str) -> Response | tuple[str, int]:
    merchant = find_logged_in_merchant()
    if merchant is None:
        return LOGIN_AGAIN, 401

    products = get_products(merchant)
    product = find_product(products, product_id)
    if product is None:
        return PRODUCT_MISSING, 404

    products.delete_one({"_id": product["_id"]})
    return render_table(merchant)


def get_orders(merchant: dict) -> Collection:
    # The database comes from the logged-in merchant, never from the request
    return mongo_client[merchant["db_name"]]["Orders"]


def notify_customer(merchant: dict, order: dict, event: str) -> bool:
    chat_id = order.get("chat_id")
    encrypted_token = merchant.get("bot_token")
    if not chat_id or not encrypted_token:
        print(f"WARNING: Order {order['order_id']} has no chat_id or no bot token, cannot notify.")
        return False

    try:
        bot_token = decrypt(encrypted_token)
    except InvalidToken:
        # The status is already saved, so the admin must still get an answer
        print("ERROR: Could not decrypt the bot token. Check MERCHANT_ENCRYPTION_KEY.")
        return False

    text = orders.make_customer_message(order, get_products(merchant), event)
    sent = send_telegram_message(bot_token, chat_id, text)
    if sent and order.get("user_id"):
        chats.save_message(mongo_client[merchant["db_name"]], order["user_id"], text)
    return sent


@app.route("/orders")
def show_orders() -> Response:
    merchant = find_logged_in_merchant()
    if merchant is None:
        return redirect(url_for("login"))

    page_number = request.args.get("page", 1, type=int)
    rows, page, total_pages, total = orders.list_page(
        get_orders(merchant), get_products(merchant), page_number
    )
    result = request.args.get("result", "")
    return render_private_page(
        "orders.html",
        merchant,
        rows=rows,
        page=page,
        total_pages=total_pages,
        total=total,
        cancel_count=orders.count_cancel_requests(get_orders(merchant)),
        message=ORDER_MESSAGES.get(result, ""),
        error=ORDER_ERRORS.get(result, ""),
        max_length=orders.MAX_TRACKING_LENGTH,
    )


def read_tracking_form() -> tuple[str, str, str]:
    """Return the courier name, the tracking number and an error code (empty if both are fine)."""
    # Splitting and joining removes extra spaces and line breaks from pasted text
    courier_name = " ".join(request.form.get("courier_name", "").split())
    tracking_number = " ".join(request.form.get("tracking_number", "").split())

    longest = max(len(courier_name), len(tracking_number))
    if longest > orders.MAX_TRACKING_LENGTH:
        return courier_name, tracking_number, "too_long"
    return courier_name, tracking_number, ""


def notify_and_describe(merchant: dict, order: dict | None, event: str) -> str:
    """Tell the customer about a saved change. Return the result code shown to the admin."""
    if order is None:
        return "not_changed"
    if notify_customer(merchant, order, event):
        return "notified"
    return "not_notified"


@app.route("/orders/<order_id>/status", methods=["POST"])
def update_order_status(order_id: str) -> Response:
    merchant = find_logged_in_merchant()
    if merchant is None:
        return redirect(url_for("login"))

    new_status = request.form.get("status", "")
    page_number = request.form.get("page", 1, type=int)

    courier_name, tracking_number, error = read_tracking_form()
    if error:
        return redirect(url_for("show_orders", page=page_number, result=error))

    order = orders.change_status(get_orders(merchant), order_id, new_status, courier_name, tracking_number)
    result = notify_and_describe(merchant, order, new_status)
    return redirect(url_for("show_orders", page=page_number, result=result))


@app.route("/orders/<order_id>/tracking", methods=["POST"])
def update_order_tracking(order_id: str) -> Response:
    merchant = find_logged_in_merchant()
    if merchant is None:
        return redirect(url_for("login"))

    page_number = request.form.get("page", 1, type=int)
    courier_name, tracking_number, error = read_tracking_form()
    if error:
        return redirect(url_for("show_orders", page=page_number, result=error))

    order = orders.change_tracking(get_orders(merchant), order_id, courier_name, tracking_number)
    result = notify_and_describe(merchant, order, "tracking")
    return redirect(url_for("show_orders", page=page_number, result=result))


@app.route("/orders/<order_id>/reject-cancel", methods=["POST"])
def reject_cancel_request(order_id: str) -> Response:
    merchant = find_logged_in_merchant()
    if merchant is None:
        return redirect(url_for("login"))

    page_number = request.form.get("page", 1, type=int)
    order = orders.close_cancel_request(get_orders(merchant), order_id, "cancel_rejected_at")
    result = notify_and_describe(merchant, order, "cancel_rejected")
    return redirect(url_for("show_orders", page=page_number, result=result))


@app.route("/orders/<order_id>/resolve-cancel", methods=["POST"])
def resolve_cancel_request(order_id: str) -> Response:
    merchant = find_logged_in_merchant()
    if merchant is None:
        return redirect(url_for("login"))

    page_number = request.form.get("page", 1, type=int)
    order = orders.close_cancel_request(get_orders(merchant), order_id, "cancel_resolved_at")
    result = notify_and_describe(merchant, order, "cancel_resolved")
    return redirect(url_for("show_orders", page=page_number, result=result))


@app.route("/orders/<order_id>/cancel", methods=["POST"])
def cancel_order(order_id: str) -> Response:
    merchant = find_logged_in_merchant()
    if merchant is None:
        return redirect(url_for("login"))

    page_number = request.form.get("page", 1, type=int)
    order = orders.cancel_paid_order(get_orders(merchant), order_id)
    result = notify_and_describe(merchant, order, "cancelled")
    return redirect(url_for("show_orders", page=page_number, result=result))


@app.route("/chats")
def show_chats() -> Response:
    merchant = find_logged_in_merchant()
    if merchant is None:
        return redirect(url_for("login"))

    chats.create_indexes(mongo_client[merchant["db_name"]])
    return render_private_page("chats.html", merchant)


# Called by static/chats.js every few seconds
@app.route("/chats/updates")
def show_chat_updates() -> Response | tuple[str, int]:
    merchant = find_logged_in_merchant()
    if merchant is None:
        return LOGIN_AGAIN, 401

    # The database comes from the logged-in merchant, so another brand's chat cannot be asked for
    db = mongo_client[merchant["db_name"]]
    user_id = request.args.get("user_id", "")
    search = request.args.get("search", "").strip()[:chats.MAX_SEARCH_LENGTH]
    # MongoDB rejects a search pattern that holds a null character
    search = search.replace("\0", "")

    messages = []
    if user_id:
        messages = chats.list_messages(db, user_id, request.args.get("after", ""))

    takeover_name = chats.find_takeover_name(db, user_id)
    response = jsonify(chats=chats.list_chats(db, search), messages=messages, takeover_name=takeover_name)
    # Customer messages should not be kept by shared browsers or proxies
    response.headers["Cache-Control"] = "no-store"
    return response


def send_to_customer(merchant: dict, user_id: str, text: str) -> bool:
    """Send a Telegram message to a customer and keep a copy for the Chats page."""
    encrypted_token = merchant.get("bot_token")
    if not encrypted_token:
        print("WARNING: No bot token saved, cannot message the customer.")
        return False

    try:
        bot_token = decrypt(encrypted_token)
    except InvalidToken:
        print("ERROR: Could not decrypt the bot token. Check MERCHANT_ENCRYPTION_KEY.")
        return False

    # In a private chat the Telegram chat id is the customer's own id
    chat_id = user_id.split(":")[-1]
    sent = send_telegram_message(bot_token, chat_id, text)
    if sent:
        chats.save_message(mongo_client[merchant["db_name"]], user_id, text)
    return sent


# The three routes below are called by static/chats.js and answer with a short error text
@app.route("/chats/takeover", methods=["POST"])
def take_over_chat() -> tuple[str, int]:
    merchant = find_logged_in_merchant()
    if merchant is None:
        return LOGIN_AGAIN, 401

    user_id = request.form.get("user_id", "")
    name = " ".join(request.form.get("name", "").split())
    if not name or len(name) > chats.MAX_NAME_LENGTH:
        return f"Enter a name of up to {chats.MAX_NAME_LENGTH} characters.", 422

    db = mongo_client[merchant["db_name"]]
    if not chats.start_takeover(db, user_id, name):
        return "This chat is already taken over or no longer exists.", 409

    if not send_to_customer(merchant, user_id, f"{name} has joined the chat."):
        return "The bot is paused, but the customer could not be notified.", 502
    return "", 204


@app.route("/chats/reply", methods=["POST"])
def reply_to_chat() -> tuple[str, int]:
    merchant = find_logged_in_merchant()
    if merchant is None:
        return LOGIN_AGAIN, 401

    user_id = request.form.get("user_id", "")
    text = request.form.get("text", "").strip()
    if not text or len(text) > chats.MAX_REPLY_LENGTH:
        return f"Enter a message of up to {chats.MAX_REPLY_LENGTH} characters.", 422

    name = chats.find_takeover_name(mongo_client[merchant["db_name"]], user_id)
    if not name:
        return "Take over the chat before replying.", 409

    if not send_to_customer(merchant, user_id, f"{name}: {text}"):
        return "The message could not be sent.", 502
    return "", 204


@app.route("/chats/leave", methods=["POST"])
def leave_chat() -> tuple[str, int]:
    merchant = find_logged_in_merchant()
    if merchant is None:
        return LOGIN_AGAIN, 401

    user_id = request.form.get("user_id", "")
    name = chats.end_takeover(mongo_client[merchant["db_name"]], user_id)
    if not name:
        return "Nobody has taken over this chat.", 409

    if not send_to_customer(merchant, user_id, f"{name} has left. The assistant is back."):
        return "The bot is back on, but the customer could not be notified.", 502
    return "", 204


# Called by static/chats.js when the admin opens the steps of a reply
@app.route("/chats/steps")
def show_message_steps() -> Response | tuple[str, int]:
    merchant = find_logged_in_merchant()
    if merchant is None:
        return LOGIN_AGAIN, 401

    # The trace id is read from this brand's own messages, never taken from the request
    db = mongo_client[merchant["db_name"]]
    trace_id = chats.find_trace_id(db, request.args.get("message_id", ""))
    if trace_id is None:
        return "This message has no recorded steps.", 404

    steps, error = traces.list_steps(trace_id)
    if error:
        return error, 503

    response = jsonify(steps=steps)
    response.headers["Cache-Control"] = "no-store"
    return response


@app.errorhandler(RequestEntityTooLarge)
def show_file_too_large(error: RequestEntityTooLarge) -> Response | tuple[str, int]:
    merchant = find_logged_in_merchant()
    if merchant is None:
        return redirect(url_for("login"))
    message = f"The file is bigger than {catalog.MAX_FILE_MB} MB. Split it and upload the parts."
    return render_catalog(merchant, error=message)


if __name__ == "__main__":
    # webhook.py uses port 5000 and langsmith_backend.py uses port 8000
    app.run(port=5001)
