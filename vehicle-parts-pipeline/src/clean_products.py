import csv
import re
from decimal import Decimal, InvalidOperation
from pathlib import Path

# AI Usage Declaration:
# The concept, problem-solving approach, and underlying logic
# were developed by me. AI tools were used to
# assist with code implementation, syntax, and debugging.
# I have reviewed and understood the implemented code.

PROJECT_FOLDER = Path(__file__).resolve().parent.parent
PROCESSED_FOLDER = PROJECT_FOLDER / "data" / "processed"

AVAILABILITY_CSV = PROCESSED_FOLDER / "partsforcars_products_availability.csv"
ENRICHED_CSV = PROCESSED_FOLDER / "partsforcars_products_enriched.csv"
ORIGINAL_CSV = PROCESSED_FOLDER / "partsforcars_products.csv"
OUTPUT_CSV = PROCESSED_FOLDER / "partsforcars_products_clean.csv"

# Prefer the latest transformed file, then the enriched file, then the original.
if AVAILABILITY_CSV.exists():
    INPUT_CSV = AVAILABILITY_CSV
elif ENRICHED_CSV.exists():
    INPUT_CSV = ENRICHED_CSV
else:
    INPUT_CSV = ORIGINAL_CSV

COLUMNS = [
    "product_name",
    "part_number",
    "price_vat_included",
    "price_vat_excluded",
    "price_status",
    "availability",
    "in_stock",
    "dispatch_time",
    "low_stock_flag",
    "category",
    "product_url",
]


def clean_text(value):
    """Trim a value and collapse repeated whitespace."""
    return " ".join((value or "").split())


def clean_price(value):
    """Convert a price such as '€19.76' to '19.76'."""
    value = clean_text(value)

    if not value or re.search(r"call\s+for\s+price", value, re.IGNORECASE):
        return ""

    value = value.replace("â‚¬", "").replace("€", "").replace(" ", "")

    if "," in value and "." not in value:
        value = value.replace(",", ".")
    elif "," in value and "." in value:
        if value.rfind(",") > value.rfind("."):
            value = value.replace(".", "").replace(",", ".")
        else:
            value = value.replace(",", "")

    try:
        return format(Decimal(value), ".2f")
    except InvalidOperation:
        return ""


def normalise_flag(value):
    """Standardise existing Yes/No values; return blank if unknown."""
    value = clean_text(value).lower()

    if value in {"yes", "true", "1", "in stock"}:
        return "Yes"
    if value in {"no", "false", "0", "out of stock"}:
        return "No"

    return ""


def derive_availability_fields(raw_availability):
    """Derive stock, dispatch, and low-stock fields from the raw message."""
    text = clean_text(raw_availability).lower()

    is_out_of_stock = any(
        phrase in text
        for phrase in ["out of stock", "sold out", "unavailable"]
    )
    is_low_stock = any(
        phrase in text
        for phrase in ["last few", "low stock", "limited stock"]
    ) or bool(re.search(r"\bonly\s+\d+\s+(?:left|remaining)\b", text))

    if is_out_of_stock:
        in_stock = "No"
    elif "in stock" in text or "available" in text or is_low_stock:
        in_stock = "Yes"
    else:
        in_stock = "Unknown"

    if is_low_stock:
        low_stock_flag = "Yes"
    elif in_stock != "Unknown":
        # No means no low-stock warning was shown, not that stock is plentiful.
        low_stock_flag = "No"
    else:
        low_stock_flag = "Unknown"

    if re.search(r"\b(same day|dispatch today|today)\b", text):
        dispatch_time = "Same day"
    elif "tomorrow" in text or "next working day" in text:
        dispatch_time = "1 working day"
    else:
        days_match = re.search(r"\b(\d+)\s+(?:working\s+)?days?\b", text)

        if days_match:
            days = int(days_match.group(1))
            if days == 0:
                dispatch_time = "Same day"
            elif days == 1:
                dispatch_time = "1 working day"
            elif days == 2:
                dispatch_time = "2 working days"
            else:
                dispatch_time = "Longer than 2 working days"
        elif "several working days" in text:
            dispatch_time = "Longer than 2 working days"
        else:
            dispatch_time = "Not stated"

    return in_stock, dispatch_time, low_stock_flag


if not INPUT_CSV.exists():
    raise FileNotFoundError(f"Input CSV not found: {INPUT_CSV}")

with INPUT_CSV.open("r", newline="", encoding="utf-8-sig") as file:
    reader = csv.DictReader(file)
    input_columns = reader.fieldnames or []

    required_columns = {
        "product_name",
        "part_number",
        "price_vat_included",
        "price_vat_excluded",
        "availability",
        "category",
        "product_url",
    }
    missing_columns = required_columns - set(input_columns)

    if missing_columns:
        raise ValueError(
            f"Input CSV is missing columns: {sorted(missing_columns)}"
        )

    rows = list(reader)

cleaned_rows = []
seen_urls = set()
duplicate_count = 0

for row in rows:
    raw_availability = clean_text(row.get("availability"))
    derived_stock, derived_dispatch, derived_low_stock = (
        derive_availability_fields(raw_availability)
    )

    included_price = clean_price(row.get("price_vat_included"))
    excluded_price = clean_price(row.get("price_vat_excluded"))

    price_status = clean_text(row.get("price_status"))
    if not price_status:
        if re.search(
            r"\bcall\s+for\s+price\b",
            " ".join(row.values()),
            re.IGNORECASE,
        ):
            price_status = "Call for Price"
        elif included_price or excluded_price:
            price_status = "Price displayed"
        else:
            price_status = "Not recorded"

    in_stock = normalise_flag(row.get("in_stock")) or derived_stock
    low_stock_flag = (
        normalise_flag(row.get("low_stock_flag")) or derived_low_stock
    )
    dispatch_time = (
        clean_text(row.get("dispatch_time")) or derived_dispatch
    )

    cleaned = {
        "product_name": clean_text(row.get("product_name")),
        "part_number": clean_text(row.get("part_number")),
        "price_vat_included": included_price,
        "price_vat_excluded": excluded_price,
        "price_status": price_status,
        "availability": raw_availability,
        "in_stock": in_stock,
        "dispatch_time": dispatch_time,
        "low_stock_flag": low_stock_flag,
        "category": clean_text(row.get("category")),
        "product_url": clean_text(row.get("product_url")),
    }

    url = cleaned["product_url"]
    if url and url in seen_urls:
        duplicate_count += 1
        continue

    if url:
        seen_urls.add(url)

    cleaned_rows.append(cleaned)

with OUTPUT_CSV.open("w", newline="", encoding="utf-8-sig") as file:
    writer = csv.DictWriter(file, fieldnames=COLUMNS)
    writer.writeheader()
    writer.writerows(cleaned_rows)

print("Input file:", INPUT_CSV)
print("Input rows:", len(rows))
print("Cleaned rows:", len(cleaned_rows))
print("Duplicate rows removed:", duplicate_count)
print("Rows with missing part number:", sum(
    not row["part_number"] for row in cleaned_rows
))
print("Rows marked Call for Price:", sum(
    row["price_status"] == "Call for Price" for row in cleaned_rows
))
print("Cleaned CSV saved to:", OUTPUT_CSV)
