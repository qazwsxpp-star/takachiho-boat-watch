
import asyncio
from playwright.async_api import async_playwright

URL = "https://eipro.jp/takachiho1/eventCalendars/index"
TARGET_DATE = "2026/12/07"

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page()

        print("正在開啟高千穗預約網站...")
        await page.goto(URL, wait_until="domcontentloaded", timeout=60000)
        await page.wait_for_timeout(8000)

        # 找到包含目標日期的週下拉選單
        week_select = page.locator(
            'select:has(option[value="2026/12/07"])'
        )

        count = await week_select.count()
        print("找到週選單數量：", count)

        if count == 0:
            print("錯誤：找不到 12/7 那週的下拉選單")
            print((await page.locator("body").inner_text())[-5000:])
            await browser.close()
            return

        # 切換到 12/7～12/13
        await week_select.first.select_option(value=TARGET_DATE)
        await page.wait_for_timeout(8000)

        # 讀取切換後的頁面
        text = await page.locator("body").inner_text()

        print("\n========== 目前日曆 ==========")
        print(text[-10000:])

        # 確認目標日期是否已經出現
        if "12/8" in text:
            print("\n成功：頁面已顯示 12/8")
        else:
            print("\n尚未確認 12/8，請檢查上方日曆內容")

        await browser.close()

asyncio.run(main())
