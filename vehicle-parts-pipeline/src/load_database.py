import csv
import getpass
import os
from decimal import Decimal, InvalidOperation
from pathlib import Path

# AI was used as a coding assistant
# Help Windows find PostgreSQL's client library.
POSTGRES_BIN = Path(r"C:\Program Files\PostgreSQL\18\bin")

if POSTGRES_BIN.exists():
    os.environ["PATH"] = (
        str(POSTGRES_BIN) + os.pathsep + os.environ.get("PATH", "")
    )
    dll_directory = os.add_dll_directory(str(POSTGRES_BIN))
else:
    dll_directory = None

import psycopg


PROJECT_FOLDER = Path(__file__).resolve().parent.parent
CSV_FILE = (
    PROJECT_FOLDER
    / "data"
    / "processed"
    / "partsforcars_products_clean.csv"
)

if not CSV_FILE.exists():
    raise FileNotFoundError(f"Cleaned CSV not found: {CSV_FILE}")


def price_or_none(value):
    """Convert a cleaned price to Decimal, or None when blank."""
    value = (value or "").strip()

    if not value:
        return None

    try:
        return Decimal(value)
    except InvalidOperation:
        return None


def flag_or_none(value):
    """Convert Yes/No/Unknown text to a PostgreSQL boolean or NULL."""
    value = (value or "").strip().lower()

    if value in {"yes", "true", "1"}:
        return True
    if value in {"no", "false", "0"}:
        return False

    return None


with CSV_FILE.open("r", newline="", encoding="utf-8-sig") as file:
    reader = csv.DictReader(file)
    rows = list(reader)

# Rows without a product URL cannot be identified uniquely in the database.
rows = [row for row in rows if row.get("product_url", "").strip()]

password = getpass.getpass("Enter your PostgreSQL password: ")

with psycopg.connect(
    host="127.0.0.1",
    port=5433,
    dbname="vehicle_parts",
    user="vehicle_app",
    password=password,
) as connection:
    with connection.cursor() as cursor:
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS products (
                product_id BIGSERIAL PRIMARY KEY,
                product_name TEXT NOT NULL,
                part_number TEXT,
                price_vat_included NUMERIC(10, 2),
                price_vat_excluded NUMERIC(10, 2),
                price_status TEXT,
                availability TEXT,
                in_stock BOOLEAN,
                dispatch_time TEXT,
                low_stock_flag BOOLEAN,
                category TEXT NOT NULL,
                product_url TEXT NOT NULL UNIQUE
            )
        """)

        # Add new fields when the table already exists from an older run.
        cursor.execute("""
            ALTER TABLE products
                ADD COLUMN IF NOT EXISTS price_status TEXT,
                ADD COLUMN IF NOT EXISTS in_stock BOOLEAN,
                ADD COLUMN IF NOT EXISTS dispatch_time TEXT,
                ADD COLUMN IF NOT EXISTS low_stock_flag BOOLEAN
        """)

        # Replace this project's table contents with the latest cleaned CSV.
        cursor.execute("DELETE FROM products")

        cursor.executemany(
            """
            INSERT INTO products (
                product_name,
                part_number,
                price_vat_included,
                price_vat_excluded,
                price_status,
                availability,
                in_stock,
                dispatch_time,
                low_stock_flag,
                category,
                product_url
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            [
                (
                    (row.get("product_name") or "").strip() or "Unknown",
                    (row.get("part_number") or "").strip() or None,
                    price_or_none(row.get("price_vat_included")),
                    price_or_none(row.get("price_vat_excluded")),
                    (row.get("price_status") or "").strip() or None,
                    (row.get("availability") or "").strip() or None,
                    flag_or_none(row.get("in_stock")),
                    (row.get("dispatch_time") or "").strip() or None,
                    flag_or_none(row.get("low_stock_flag")),
                    (row.get("category") or "").strip() or "Unknown",
                    row["product_url"].strip(),
                )
                for row in rows
            ],
        )

        cursor.execute("SELECT COUNT(*) FROM products")
        database_count = cursor.fetchone()[0]

        print("CSV rows loaded:", len(rows))
        print("Rows now in PostgreSQL:", database_count)
        print("Database: vehicle_parts")
        print("Table: products")
