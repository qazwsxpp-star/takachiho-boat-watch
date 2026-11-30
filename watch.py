
import asyncio
from playwright.async_api import async_playwright

URL = "https://eipro.jp/takachiho1/eventCalendars/index"

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page()

        await page.goto(URL, wait_until="domcontentloaded", timeout=60000)
        await page.wait_for_timeout(8000)

        selector = page.locator(
            'select:has(option[value="2026/12/07"])'
        )
        await selector.first.select_option(value="2026/12/07")
        await page.wait_for_timeout(8000)

        events = await page.locator("a.fc-event").evaluate_all("""
        elements => elements.filter(el => {
            const date = el.querySelector(
                'input[name="data[service_start_datetime]"]'
            )?.value || "";
            return date.startsWith("2026/12/08");
        }).slice(0, 3).map(el => ({
            html: el.outerHTML,
            parent: el.parentElement?.outerHTML?.slice(0, 2000) || ""
        }))
        """)

        print("===== 12/8 時段原始 HTML =====")
        for i, item in enumerate(events, 1):
            print("\\n--- 時段", i, "---")
            print(item["html"])
            print("\\n--- 外層日曆結構 ---")
            print(item["parent"])

        await browser.close()

asyncio.run(main())
