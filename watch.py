
import asyncio
from playwright.async_api import async_playwright

URL = "https://eipro.jp/takachiho1/eventCalendars/index"

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        page = await browser.new_page()
        await page.goto(URL, wait_until="networkidle", timeout=60000)
        await page.wait_for_timeout(10000)

        print("===== 高千穗峽預約日曆讀取測試 =====")
        print("網址：", page.url)
        print("標題：", await page.title())
        print("===== 頁面內容 =====")
        print((await page.locator("body").inner_text())[:12000])

        await browser.close()

asyncio.run(main())

