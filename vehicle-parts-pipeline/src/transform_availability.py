import csv
import re
from pathlib import Path

# AI Usage Declaration:
# The original concept, design, and proposed solution are my own.
# Generative AI was used to translate my ideas and logic into
# Python code and assist with its implementation.
# I have reviewed and understood the functionality of the code.

PROJECT_FOLDER = Path(__file__).resolve().parent.parent

ENRICHED_CSV = (
    PROJECT_FOLDER
    / "data"
    / "processed"
    / "partsforcars_products_enriched.csv"
)

ORIGINAL_CSV = (
    PROJECT_FOLDER
    / "data"
    / "processed"
    / "partsforcars_products.csv"
)

OUTPUT_CSV = (
    PROJECT_FOLDER
    / "data"
    / "processed"
    / "partsforcars_products_availability.csv"
)


def transform_availability(value):
    text = " ".join((value or "").lower().split())

    if not text:
        return {
            "in_stock": "Unknown",
            "dispatch_time": "Not stated",
            "low_stock_flag": "Unknown",
        }

    is_out = any(term in text for term in [
        "out of stock",
        "sold out",
        "unavailable",
    ])

    is_low = any(term in text for term in [
        "last few",
        "low stock",
        "limited stock",
    ]) or bool(re.search(r"\bonly\s+\d+\s+(?:left|remaining)\b", text))

    if is_out:
        in_stock = "No"
    elif "in stock" in text or "available" in text or is_low:
        in_stock = "Yes"
    else:
        in_stock = "Unknown"

    if is_low:
        low_stock_flag = "Yes"
    elif in_stock != "Unknown":
        low_stock_flag = "No"
    else:
        low_stock_flag = "Unknown"

    if re.search(r"\b(same day|dispatch today|today)\b", text):
        dispatch_time = "Same day"
    elif "tomorrow" in text or "next working day" in text:
        dispatch_time = "1 working day"
    else:
        days_match = re.search(r"\b(\d+)\s+working\s+days?\b", text)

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

    return {
        "in_stock": in_stock,
        "dispatch_time": dispatch_time,
        "low_stock_flag": low_stock_flag,
    }


def main():
    # Use the enriched file if you have created it; otherwise use the original.
    input_csv = ENRICHED_CSV if ENRICHED_CSV.exists() else ORIGINAL_CSV

    with input_csv.open("r", encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        rows = list(reader)
        columns = list(reader.fieldnames or [])

    new_columns = ["in_stock", "dispatch_time", "low_stock_flag"]

    for column in new_columns:
        if column not in columns:
            columns.append(column)

    for row in rows:
        result = transform_availability(row.get("availability", ""))
        row.update(result)

    with OUTPUT_CSV.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)

    print("Rows transformed:", len(rows))
    print("Input file:", input_csv)
    print("Output file:", OUTPUT_CSV)


if __name__ == "__main__":
    main()
