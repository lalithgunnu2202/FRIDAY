import csv
import io
import math
import re
from urllib.parse import urlparse
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile

from openpyxl import Workbook, load_workbook
from pymongo.collection import Collection
from pymongo.errors import BulkWriteError, DuplicateKeyError

REQUIRED_COLUMNS = ["prod_id", "title", "price", "stock_available", "image_src"]
OPTIONAL_COLUMNS = ["body_html", "type", "tags"]
ALL_COLUMNS = REQUIRED_COLUMNS + OPTIONAL_COLUMNS

PAGE_SIZE = 15
MAX_FILE_MB = 2
MAX_ROWS = 5000
# Stops a sheet with huge numbers of empty formatted rows from keeping the server busy
MAX_SCANNED_ROWS = 20000

PROD_ID_PATTERN = re.compile(r"[A-Za-z0-9_-]{1,30}")
# The bot sends title and description in one photo caption, which Telegram cuts off at 1024
MAX_TITLE_LENGTH = 100
MAX_DESCRIPTION_LENGTH = 700
MAX_PRICE = 10_000_000
MAX_STOCK = 1_000_000


def cell_to_text(value: object) -> str:
    if value is None:
        return ""
    # Excel stores 5 as 5.0, which would turn product id 101 into "101.0"
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return str(value).strip()


def read_csv_rows(data: bytes) -> list:
    # utf-8-sig removes the invisible mark Excel puts at the start of a CSV
    text = data.decode("utf-8-sig")
    reader = csv.reader(io.StringIO(text, newline=""))

    rows = []
    for row in reader:
        rows.append(row)
        if len(rows) > MAX_SCANNED_ROWS:
            break
    return rows


def read_excel_rows(data: bytes) -> list:
    workbook = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    sheet = workbook.worksheets[0]
    # Some programs save a wrong sheet size, which would hide rows
    sheet.reset_dimensions()

    rows = []
    for row in sheet.iter_rows(values_only=True):
        rows.append(row)
        if len(rows) > MAX_SCANNED_ROWS:
            break
    workbook.close()
    return rows


def read_rows(filename: str, data: bytes) -> tuple[list, str]:
    """Return the rows of the file and an error message, which is empty on success."""
    name = filename.lower()
    if name.endswith(".csv"):
        try:
            return read_csv_rows(data), ""
        except (UnicodeDecodeError, csv.Error):
            return [], "Could not read the CSV file. Save it as 'CSV UTF-8' and try again."

    if name.endswith(".xlsx"):
        try:
            return read_excel_rows(data), ""
        except (BadZipFile, KeyError, ValueError, ParseError):
            return [], "Could not read the Excel file. Save it again as .xlsx and try again."

    return [], "Choose a .csv or .xlsx file."


def check_header(header: list) -> str:
    missing = []
    for column in REQUIRED_COLUMNS:
        if column not in header:
            missing.append(column)
    if missing:
        return f"The first row is missing these columns: {', '.join(missing)}."

    for column in ALL_COLUMNS:
        if header.count(column) > 1:
            return f"The column {column} appears more than once."
    return ""


def read_catalog_file(filename: str, data: bytes) -> tuple[list, str]:
    """Return (row number, values by column) pairs and an error message."""
    rows, error = read_rows(filename, data)
    if error:
        return [], error
    if not rows:
        return [], "The file is empty."
    if len(rows) > MAX_SCANNED_ROWS:
        return [], f"The file is too long. Upload at most {MAX_ROWS} products at a time."

    header = []
    for cell in rows[0]:
        header.append(cell_to_text(cell).lower())
    error = check_header(header)
    if error:
        return [], error

    records = []
    for row_number, row in enumerate(rows[1:], start=2):
        record = {}
        for column, cell in zip(header, row):
            if column in ALL_COLUMNS:
                record[column] = cell_to_text(cell)
        if any(record.values()):
            records.append((row_number, record))

    if not records:
        return [], "The file has a header row but no products."
    if len(records) > MAX_ROWS:
        return [], f"The file has too many products. Upload at most {MAX_ROWS} at a time."
    return records, ""


def parse_price(text: str) -> float | None:
    try:
        price = float(text)
    except ValueError:
        return None
    if not math.isfinite(price):
        return None

    price = round(price, 2)
    if price <= 0 or price > MAX_PRICE:
        return None
    if price.is_integer():
        return int(price)
    return price


def parse_stock(text: str) -> int | None:
    try:
        stock = int(text)
    except ValueError:
        return None
    if stock < 0 or stock > MAX_STOCK:
        return None
    return stock


def is_web_url(text: str) -> bool:
    if " " in text:
        return False
    try:
        parts = urlparse(text)
    except ValueError:
        return False
    return parts.scheme in ["http", "https"] and parts.netloc != ""


def split_tags(text: str) -> list:
    tags = []
    for part in text.split(","):
        tag = part.strip()
        if tag:
            tags.append(tag)
    return tags


def build_product(values: dict) -> tuple[dict, str]:
    """Turn text values into a product. Return the product and an error message."""
    prod_id = values.get("prod_id", "").strip()
    title = values.get("title", "").strip()
    description = values.get("body_html", "").strip()
    image_src = values.get("image_src", "").strip()
    price = parse_price(values.get("price", "").strip())
    stock = parse_stock(values.get("stock_available", "").strip())

    if not PROD_ID_PATTERN.fullmatch(prod_id):
        return {}, "prod_id needs 1 to 30 characters: letters, numbers, _ or -."
    if not title or len(title) > MAX_TITLE_LENGTH:
        return {}, f"title needs 1 to {MAX_TITLE_LENGTH} characters."
    if price is None:
        return {}, f"price must be a number above 0 and up to {MAX_PRICE}, without commas or symbols."
    if stock is None:
        return {}, f"stock_available must be a whole number from 0 to {MAX_STOCK}."
    if not is_web_url(image_src):
        return {}, "image_src must be a link starting with http:// or https://."
    if len(description) > MAX_DESCRIPTION_LENGTH:
        return {}, f"body_html can have at most {MAX_DESCRIPTION_LENGTH} characters."

    product = {
        "prod_id": prod_id,
        "title": title,
        # The bot's product search also looks at the handle
        "handle": title.lower().replace(" ", "-"),
        "body_html": description,
        "type": values.get("type", "").strip(),
        "tags": split_tags(values.get("tags", "")),
        "price": price,
        "stock_available": stock,
        "image_src": image_src,
    }
    return product, ""


def find_existing_ids(products: Collection, prod_ids: list) -> set:
    found = products.find({"prod_id": {"$in": prod_ids}}, {"prod_id": 1})
    existing_ids = set()
    for product in found:
        existing_ids.add(product["prod_id"])
    return existing_ids


def import_products(products: Collection, records: list) -> tuple[int, list]:
    """Add the valid new rows. Return how many were added and why others were skipped."""
    # Same index as test_scripts/add_dummy_products.py, so one id can never be saved twice
    products.create_index("prod_id", unique=True)

    prod_ids = []
    for _, record in records:
        prod_ids.append(record.get("prod_id", ""))
    existing_ids = find_existing_ids(products, prod_ids)

    new_products = []
    skipped = []
    ids_in_file = set()
    for row_number, record in records:
        product, error = build_product(record)
        if error:
            skipped.append(f"Row {row_number}: {error}")
            continue

        prod_id = product["prod_id"]
        if prod_id in existing_ids:
            skipped.append(f"Row {row_number}: {prod_id} is already in your catalog.")
            continue
        if prod_id in ids_in_file:
            skipped.append(f"Row {row_number}: {prod_id} is repeated in this file.")
            continue

        ids_in_file.add(prod_id)
        # The bot sorts search results by this count
        product["orders"] = 0
        new_products.append(product)

    if not new_products:
        return 0, skipped

    try:
        products.insert_many(new_products, ordered=False)
    except BulkWriteError as error:
        # Another upload added some of the same ids after the check above
        added = error.details["nInserted"]
        failed = len(new_products) - added
        skipped.append(f"{failed} products could not be saved. Upload the file again to see why.")
        return added, skipped
    return len(new_products), skipped


def add_product(products: Collection, values: dict) -> str:
    """Add one product. Return an error message, or an empty string on success."""
    product, error = build_product(values)
    if error:
        return error

    products.create_index("prod_id", unique=True)
    product["orders"] = 0
    try:
        products.insert_one(product)
    except DuplicateKeyError:
        return f"{product['prod_id']} is already in your catalog."
    return ""


def list_page(products: Collection, page: int) -> tuple[list, int, int, int]:
    """Return the products of one page, the page number, the page count and the total."""
    total = products.count_documents({})
    total_pages = max(1, math.ceil(total / PAGE_SIZE))
    # A page number from the address bar may be out of range
    page = min(max(page, 1), total_pages)

    skip = (page - 1) * PAGE_SIZE
    found = products.find({}).sort("_id", 1).skip(skip).limit(PAGE_SIZE)
    return list(found), page, total_pages, total


def product_to_values(product: dict) -> dict:
    """Turn a saved product back into the text shown in the edit form."""
    values = {}
    for column in ALL_COLUMNS:
        values[column] = product.get(column, "")

    tags = product.get("tags", "")
    if isinstance(tags, list):
        values["tags"] = ", ".join(tags)
    return values


DOWNLOAD_TYPES = {
    "csv": "text/csv; charset=utf-8",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}
# Excel and Sheets run a cell that starts with one of these as a formula
FORMULA_STARTS = ["=", "+", "-", "@", "\t", "\r"]


def protect_text(value: object) -> object:
    if isinstance(value, str) and value[:1] in FORMULA_STARTS:
        # The quote makes the spreadsheet show the text instead of running it
        return "'" + value
    return value


def list_export_rows(products: Collection) -> list:
    """Return the header row and one row per product, in the same columns as an upload."""
    rows = [ALL_COLUMNS]
    for product in products.find({}).sort("_id", 1):
        values = product_to_values(product)
        row = []
        for column in ALL_COLUMNS:
            row.append(protect_text(values[column]))
        rows.append(row)
    return rows


def make_csv(rows: list) -> bytes:
    buffer = io.StringIO()
    csv.writer(buffer).writerows(rows)
    # The mark at the start makes Excel read the file as UTF-8. Uploads accept it
    return ("\ufeff" + buffer.getvalue()).encode("utf-8")


def make_xlsx(rows: list) -> bytes:
    # write_only keeps memory low for a big catalog
    workbook = Workbook(write_only=True)
    sheet = workbook.create_sheet("Catalog")
    for row in rows:
        sheet.append(row)

    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()
