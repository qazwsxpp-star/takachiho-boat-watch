
import asyncio
from playwright.async_api import async_playwright

URL = "https://eipro.jp/takachiho1/eventCalendars/index"

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page()

        await page.goto(
            URL,
            wait_until="domcontentloaded",
            timeout=60000
        )
        await page.wait_for_timeout(8000)

        for week in ["2026/11/30", "2026/12/07"]:
            print("\n" + "=" * 50)
            print("檢查週次：", week)
            print("=" * 50)

            selector = page.locator(
                f'select:has(option[value="{week}"])'
            )

            await selector.first.select_option(value=week)
            await page.wait_for_timeout(8000)

            result = await page.locator(
                ".service_remain"
            ).evaluate_all("""
                elements => elements.map((el, index) => {
                    let current = el;
                    const ancestors = [];

                    for (let i = 0; i < 7 && current; i++) {
                        ancestors.push({
                            level: i,
                            tag: current.tagName,
                            id: current.id,
                            class: current.className,
                            text: (current.innerText || "")
                                .trim()
                                .slice(0, 500),
                            html: current.outerHTML.slice(0, 3000)
                        });
                        current = current.parentElement;
                    }

                    return {
                        index,
                        boat: el.innerText.trim(),
                        ancestors
                    };
                })
            """)

            print("船位筆數：", len(result))

            for item in result:
                print("\n船位：", item["boat"])
                for ancestor in item["ancestors"]:
                    print("\n--- 上層", ancestor["level"], "---")
                    print("TAG:", ancestor["tag"])
                    print("ID:", ancestor["id"])
                    print("CLASS:", ancestor["class"])
                    print("TEXT:", ancestor["text"])
                    print("HTML:", ancestor["html"])

        await browser.close()

asyncio.run(main())
