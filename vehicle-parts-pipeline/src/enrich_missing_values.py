import asyncio
import csv
import re
from pathlib import Path

from playwright.async_api import async_playwright

# AI Acknowledgement: This function was generated using ChatGPT
# to identify and enrich missing values in the product dataset.

PROJECT_FOLDER = Path(__file__).resolve().parent.parent

ORIGINAL_CSV = (
    PROJECT_FOLDER
    / "data"
    / "processed"
    / "partsforcars_products.csv"
)

ENRICHED_CSV = (
    PROJECT_FOLDER
    / "data"
    / "processed"
    / "partsforcars_products_enriched.csv"
)

# Continue from the enriched CSV if it already exists.
INPUT_CSV = ENRICHED_CSV if ENRICHED_CSV.exists() else ORIGINAL_CSV
OUTPUT_CSV = ENRICHED_CSV


def write_csv(rows, columns):
    """Save the current data to the enriched CSV."""
    with OUTPUT_CSV.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)


def get_page_values(body_text, heading):
    """Find product details in the visible text of one product page."""
    text = " ".join((body_text or "").split())
    values = {}

    if heading and heading.strip():
        heading = " ".join(heading.split())
        values["product_name"] = heading

        # Begin near the current product heading.
        start = text.find(heading)
        if start >= 0:
            text = text[start:]

    # Exclude recommendations and recently viewed products.
    for marker in ["Frequently bought with", "Recently viewed"]:
        position = text.lower().find(marker.lower())
        if position >= 0:
            text = text[:position]

    # The current product's information appears before its basket button.
    basket_position = text.lower().find("add to basket")
    if basket_position >= 0:
        text = text[:basket_position + len("add to basket")]

    # Find the product's part number.
    part_match = re.search(
        r"\bPart number\s+([A-Z0-9][A-Z0-9._/-]*)",
        text,
        re.IGNORECASE,
    )
    if part_match:
        values["part_number"] = part_match.group(1).strip()

    # Find VAT-inclusive price formats.
    included_patterns = [
        r"€\s*([\d,]+[.,]\d{2})\s*VAT\s*INC\b",
        r"€\s*([\d,]+[.,]\d{2})\s*VAT\s*INCL(?:UDED)?\b",
        r"€\s*([\d,]+[.,]\d{2})\s*INCL(?:UDING)?\s*VAT\b",
    ]

    included_match = None
    for pattern in included_patterns:
        included_match = re.search(pattern, text, re.IGNORECASE)
        if included_match:
            values["price_vat_included"] = f"€{included_match.group(1)}"
            break

    # Find VAT-exclusive price formats.
    excluded_patterns = [
        r"€\s*([\d,]+[.,]\d{2})\s*VAT\s*EX\b",
        r"€\s*([\d,]+[.,]\d{2})\s*VAT\s*EXCL(?:UDED)?\b",
        r"€\s*([\d,]+[.,]\d{2})\s*EXCL(?:UDING)?\s*VAT\b",
    ]

    excluded_match = None
    for pattern in excluded_patterns:
        excluded_match = re.search(pattern, text, re.IGNORECASE)
        if excluded_match:
            values["price_vat_excluded"] = f"€{excluded_match.group(1)}"
            break

    # Record why a numerical price may be blank.
    if re.search(r"\bcall\s+for\s+price\b", text, re.IGNORECASE):
        values["price_status"] = "Call for Price"
    elif included_match or excluded_match:
        values["price_status"] = "Price displayed"
    else:
        values["price_status"] = "No price displayed"

    # Find stock status independently of price.
    stock_match = re.search(
        r"\b(out of stock|sold out|last few(?: items)?(?: in stock)?|"
        r"in stock(?: with supplier available in \d+\s+working days?)?)\b",
        text,
        re.IGNORECASE,
    )

    dispatch_match = re.search(
        r"\b(?:order now for )?dispatch(?:ed)?\s+"
        r"(?:in\s+)?(?:today|tomorrow|\d+\s+working days?)\b",
        text,
        re.IGNORECASE,
    )

    availability_parts = []

    if stock_match:
        availability_parts.append(stock_match.group(1).strip())

    if dispatch_match:
        availability_parts.append(dispatch_match.group(0).strip())

    if availability_parts:
        values["availability"] = " ".join(availability_parts)

    return values


async def main():
    if not INPUT_CSV.exists():
        print(f"Input CSV not found: {INPUT_CSV}")
        return

    # Check before browsing that the output file is not locked by Excel.
    try:
        if OUTPUT_CSV.exists():
            with OUTPUT_CSV.open("a", encoding="utf-8"):
                pass
    except PermissionError:
        print("Cannot write to the enriched CSV.")
        print("Close it in Excel, then run this script again.")
        return

    with INPUT_CSV.open("r", encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        rows = list(reader)
        columns = list(reader.fieldnames or [])

    if not columns:
        print("The input CSV has no column headings.")
        return

    # Add the new price status column if it does not exist yet.
    if "price_status" not in columns:
        columns.append("price_status")

    fields_to_fill = [
        "product_name",
        "part_number",
        "price_vat_included",
        "price_vat_excluded",
        "availability",
        "price_status",
    ]

    # Existing numerical prices already mean that a price was displayed.
    for row in rows:
        has_price = (
            row.get("price_vat_included", "").strip()
            or row.get("price_vat_excluded", "").strip()
        )
        if has_price and not row.get("price_status", "").strip():
            row["price_status"] = "Price displayed"

    # Visit rows that still have at least one blank field.
    rows_to_visit = [
        index
        for index, row in enumerate(rows)
        if row.get("product_url", "").strip()
        and any(not row.get(field, "").strip() for field in fields_to_fill)
    ]

    print("Products in CSV:", len(rows))
    print("Product pages to check:", len(rows_to_visit))
    print("Input file:", INPUT_CSV)
    print("Output file:", OUTPUT_CSV)

    updated_cells = 0

    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(
            channel="msedge",
            headless=False,
        )
        page = await browser.new_page()

        for count, index in enumerate(rows_to_visit, start=1):
            row = rows[index]
            url = row["product_url"].strip()

            try:
                response = await page.goto(
                    url,
                    wait_until="domcontentloaded",
                    timeout=60000,
                )
                await page.wait_for_timeout(2500)

                if not response or response.status != 200:
                    print(
                        f"{count}/{len(rows_to_visit)}: "
                        f"page unavailable, status "
                        f"{response.status if response else 'unknown'}"
                    )
                    continue

                body_text = await page.locator("body").inner_text()

                heading_locator = page.locator("h1").first
                heading = (
                    await heading_locator.text_content()
                    if await heading_locator.count()
                    else ""
                )

                page_values = get_page_values(body_text, heading or "")

                # Fill blank cells only; preserve existing values.
                for field in fields_to_fill:
                    if (
                        not row.get(field, "").strip()
                        and page_values.get(field)
                    ):
                        row[field] = page_values[field]
                        updated_cells += 1

                # Save progress after each successfully inspected page.
                write_csv(rows, columns)
                print(f"{count}/{len(rows_to_visit)} checked")

            except PermissionError:
                print("\nThe enriched CSV is locked or cannot be written.")
                print("Close it in Excel, then run the script again.")
                await browser.close()
                return

            except Exception as error:
                print(f"{count}/{len(rows_to_visit)}: error on {url}: {error}")

            await page.wait_for_timeout(1000)

        await browser.close()

    write_csv(rows, columns)

    print("\nFinished.")
    print("Product pages checked:", len(rows_to_visit))
    print("Blank cells filled:", updated_cells)
    print("Updated CSV saved to:", OUTPUT_CSV)


if __name__ == "__main__":
    asyncio.run(main())
