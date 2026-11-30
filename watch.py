
import asyncio
from playwright.async_api import async_playwright

URL = "https://eipro.jp/takachiho1/eventCalendars/index"

WEEKS = [
    ("2026/11/30", "12/6"),
    ("2026/12/07", "12/7、12/8"),
]

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page()

        print("正在開啟高千穗預約網站...")
        await page.goto(URL, wait_until="domcontentloaded", timeout=60000)
        await page.wait_for_timeout(8000)

        for week_date, target_days in WEEKS:
            print("\n" + "=" * 50)
            print(f"正在檢查：{target_days}")
            print("=" * 50)

            selector = page.locator(
                f'select:has(option[value="{week_date}"])'
            )

            if await selector.count() == 0:
                print("找不到週選單：", week_date)
                continue

            await selector.first.select_option(value=week_date)
            await page.wait_for_timeout(8000)

            print("\n--- 日曆文字 ---")
            body_text = await page.locator("body").inner_text()
            print(body_text[-5000:])

            print("\n--- 船位文字及附近 HTML ---")

            for frame in page.frames:
                try:
                    result = await frame.locator("body").evaluate("""
                        el => {
                            const all = [...el.querySelectorAll('*')];
                            return all
                              .filter(x => x.children.length === 0)
                              .filter(x => /残|艇|満席|予約|×|砂時計/.test(x.textContent.trim()))
                              .map(x => ({
                                  text: x.textContent.trim(),
                                  html: x.parentElement?.parentElement?.outerHTML?.slice(0, 1800)
                              }))
                              .slice(0, 100);
                        }
                    """)
                    print(result)
                except Exception as e:
                    print("讀取失敗：", str(e))

        await browser.close()

asyncio.run(main())
