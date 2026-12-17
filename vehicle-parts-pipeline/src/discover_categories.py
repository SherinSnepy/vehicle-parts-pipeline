import asyncio
import json
from pathlib import Path
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup
from playwright.async_api import async_playwright


CATEGORY_INDEX_URL = "https://partsforcars.ie/car-parts"
ALLOWED_HOSTS = {"partsforcars.ie", "www.partsforcars.ie"}

# These are general site pages, not product categories.
EXCLUDED_PATHS = {
    "car-parts",
    "brands",
    "brand",
    "search",
    "account",
    "contact",
    "about",
    "login",
    "basket",
    "checkout",
}

# AI Acknowledgement: This section was initially generated using
# ChatGPT and subsequently modified by the author.

async def main():
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(
            channel="msedge",
            headless=False,
        )
        page = await browser.new_page()

        response = await page.goto(
            CATEGORY_INDEX_URL,
            wait_until="domcontentloaded",
            timeout=60000,
        )
        await page.wait_for_timeout(4000)

        # Scroll to allow category links to load further down the page.
        for _ in range(3):
            await page.mouse.wheel(0, 1000)
            await page.wait_for_timeout(500)

        print("Page status:", response.status if response else "No response")
        print("Page title:", await page.title())
        print("Loaded URL:", page.url)

        soup = BeautifulSoup(await page.content(), "html.parser")
        discovered = {}

        menu_links = soup.select(
            ".incart_desktop_menu_drop_product_right_table a[href]"
        )
        print("Desktop submenu links:", len(menu_links))
        
        for link in menu_links:
            label = " ".join(link.get_text(" ", strip=True).split())
            href = link.get("href", "").strip()

            if not href:
                continue

            full_url = urljoin(CATEGORY_INDEX_URL, href)
            parsed = urlparse(full_url)

            if parsed.hostname not in ALLOWED_HOSTS:
                continue

            path = parsed.path.strip("/")
            if not path or "/" in path:
                continue

            if path.lower() in EXCLUDED_PATHS:
                continue

            if not label:
                label = link.get("aria-label", "").strip()

            if label:
                category_url = f"https://partsforcars.ie/{path}"
                discovered[category_url] = label

        await browser.close()

    project_folder = Path(__file__).resolve().parent.parent
    output_file = project_folder / "data" / "raw" / "category_urls.json"
    output_file.parent.mkdir(parents=True, exist_ok=True)

    categories = [
        {"category_name": name, "category_url": url}
        for url, name in sorted(discovered.items())
    ]

    output_file.write_text(
        json.dumps(categories, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    print("Category links discovered:", len(categories))
    for category in categories:
        print(f"{category['category_name']}: {category['category_url']}")

    print("Saved list to:", output_file)


asyncio.run(main())
