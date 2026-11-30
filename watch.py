
import asyncio
from playwright.async_api import async_playwright

URL = "https://eipro.jp/takachiho1/eventCalendars/index"

WEEKS = [
    ("2026/11/30", ["2026/12/06"]),
    ("2026/12/07", ["2026/12/07", "2026/12/08"]),
]

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page()

        print("開啟高千穗預約網站...")
        await page.goto(URL, wait_until="domcontentloaded", timeout=60000)
        await page.wait_for_timeout(8000)

        for week, target_dates in WEEKS:
            print("\n" + "=" * 40)
            print("檢查週次：", week)
            print("=" * 40)

            selector = page.locator(
                f'select:has(option[value="{week}"])'
            )
            await selector.first.select_option(value=week)
            await page.wait_for_timeout(8000)

            result = await page.evaluate("""
            (targetDates) => {
                const output = [];

                for (const date of targetDates) {
                    const events = [...document.querySelectorAll("a.fc-event")]
                        .filter(el => {
                            const value = el.querySelector(
                                'input[name="data[service_start_datetime]"]'
                            )?.value || "";
                            return value.startsWith(date);
                        })
                        .map(el => ({
                            date: el.querySelector(
                                'input[name="data[service_start_datetime]"]'
                            )?.value || "",
                            time: el.querySelector(".fc-time")
                                ?.getAttribute("data-full") || "",
                            boats: el.querySelector(".service_remain")
                                ?.innerText.trim() || "",
                            text: el.innerText.trim(),
                            class: el.className
                        }));

                    const xElements = [...document.querySelectorAll("body *")]
                        .filter(el =>
                            el.children.length === 0 &&
                            el.innerText?.trim() === "×"
                        )
                        .map(el => ({
                            tag: el.tagName,
                            class: el.className?.toString() || "",
                            parent: el.parentElement?.outerHTML?.slice(0, 500) || ""
                        }));

                    output.push({
                        date,
                        events,
                        xElements: xElements.slice(0, 20)
                    });
                }

                return output;
            }
            """, target_dates)

            for day in result:
                print("\\n日期：", day["date"])
                print("有船位事件數：", len(day["events"]))

                for event in day["events"]:
                    print(
                        event["date"],
                        event["time"],
                        event["boats"]
                    )

                print("× 標記範例：")
                for item in day["xElements"][:5]:
                    print(item)

        await browser.close()

asyncio.run(main())
