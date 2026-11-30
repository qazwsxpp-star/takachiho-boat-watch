
import asyncio
from playwright.async_api import async_playwright

URL = "https://eipro.jp/takachiho1/eventCalendars/index"
TARGET_WEEK = "2026/12/07～2026/12/13"

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        page = await browser.new_page()
        await page.goto(URL, wait_until="networkidle", timeout=60000)
        await page.wait_for_timeout(5000)

        print("目前頁面：")
        print((await page.locator("body").inner_text())[:3000])

        # 點選 12/7～12/13 這一週
        week = page.get_by_text(TARGET_WEEK, exact=True)

        print("找到目標週的文字數量：", await week.count())

        if await week.count() > 0:
            await week.first.click()
            await page.wait_for_timeout(5000)

        text = await page.locator("body").inner_text()

        print("===== 切換後的預約日曆 =====")
        print(text[-10000:])

        await browser.close()

asyncio.run(main())
