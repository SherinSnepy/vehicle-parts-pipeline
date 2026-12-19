# AI was used as a coding assistant to implement my original
# ideas and problem-solving approach.

import asyncio
from bs4 import BeautifulSoup
from playwright.async_api import async_playwright


INDEX_URL = "https://partsforcars.ie/car-parts"

EXAMPLES = {
    "car parts",
    "oils & fluids",
}


def clean_text(element):
    if element is None:
        return ""
    return " ".join(element.get_text(" ", strip=True).split())


async def main():
    async with async_playwright() as playwright:
        browser = await playwright.chromium.launch(
            channel="msedge",
            headless=False,
        )
        page = await browser.new_page()

        response = await page.goto(
            INDEX_URL,
            wait_until="domcontentloaded",
            timeout=60000,
        )
        await page.wait_for_timeout(4000)

        soup = BeautifulSoup(await page.content(), "html.parser")

        print("Page status:", response.status if response else "No response")

        for link in soup.select("a[href]"):
            label = clean_text(link).lower()

            if not label:
                label = link.get("aria-label", "").strip().lower()

            if label not in EXAMPLES:
                continue

            print(f"\nLINK: {clean_text(link)}")
            print("HREF:", link.get("href", ""))

            parent = link
            for level in range(1, 9):
                parent = parent.parent
                if parent is None:
                    break

                classes = " ".join(parent.get("class", []))
                element_id = parent.get("id", "")
                text = clean_text(parent)[:160]

                print(
                    f"Parent {level}: "
                    f"<{parent.name}> "
                    f"class='{classes}' id='{element_id}' "
                    f"text='{text}'"
                )

        await browser.close()


asyncio.run(main())
