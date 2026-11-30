
import asyncio
import json
import os
import re
import urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo
from pathlib import Path
from playwright.async_api import async_playwright

URL = "https://eipro.jp/takachiho1/eventCalendars/index"
STATE_FILE = Path("state.json")

WEEKS = {
    "2026/11/30": ["2026/12/06"],
    "2026/12/07": ["2026/12/07", "2026/12/08"],
}


def telegram(message):
    token = os.environ["TG_BOT_TOKEN"]
    chat_id = os.environ["TG_CHAT_ID"]

    url = f"https://api.telegram.org/bot{token}/sendMessage"
    data = json.dumps({
        "chat_id": chat_id,
        "text": message
    }).encode("utf-8")

    req = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json"}
    )

    with urllib.request.urlopen(req, timeout=30) as response:
        result = json.loads(response.read().decode("utf-8"))

    if not result.get("ok"):
        raise RuntimeError("Telegram 傳送失敗")


def notify(message):
    try:
        telegram(message)
        print("Telegram 傳送成功")
    except Exception as error:
        print("Telegram 傳送失敗：", error)


async def check_calendar():
    results = {}

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page()

        print("開啟高千穗預約網站...")

        await page.goto(
            URL,
            wait_until="domcontentloaded",
            timeout=60000
        )

        await page.wait_for_timeout(8000)

        for week, dates in WEEKS.items():
            selector = page.locator(
                f'select:has(option[value="{week}"])'
            )

            await selector.first.select_option(value=week)
            await page.wait_for_timeout(8000)

            events = await page.locator("a.fc-event").evaluate_all("""
            elements => elements.map(el => {
                const getValue = name =>
                    el.querySelector(
                        `input[name="data[${name}]"]`
                    )?.value || "";

                const icon = el.querySelector(".service_icon i");

                return {
                    date: getValue("service_start_datetime"),
                    time: el.querySelector(".fc-time")
                        ?.getAttribute("data-full") || "",
                    remain: el.querySelector(".service_remain")
                        ?.innerText.trim() || "",
                    icon: icon?.className || ""
                };
            })
            """)

            for date in dates:
                day_events = [
                    event for event in events
                    if event["date"].startswith(date)
                ]

                if not day_events:
                    raise RuntimeError(
                        f"{date} 沒有讀到日曆資料，停止更新狀態"
                    )

                for event in day_events:
                    remain = event["remain"]
                    icon = event["icon"]

                    if remain:
                        match = re.search(r"(\d+)", remain)

                        if match:
                            status = "available"
                            boats = int(match.group(1))
                        else:
                            status = "unknown"
                            boats = None

                    elif "fa-times" in icon:
                        status = "closed"
                        boats = 0

                    elif "fa-hourglass" in icon:
                        status = "not_open"
                        boats = None

                    else:
                        status = "unknown"
                        boats = None

                    key = event["date"]

                    results[key] = {
                        "status": status,
                        "boats": boats,
                        "time": event["time"]
                    }

                    print(
                        key,
                        event["time"],
                        status,
                        boats
                    )

        await browser.close()

    return results


def build_message(current):
    available = []

    for key, item in current.items():
        if (
            item.get("status") == "available"
            and item.get("boats") is not None
            and item.get("time")
        ):
            date = key[:10].replace("-", "/")

            available.append({
                "date": date,
                "time": item["time"],
                "boats": item["boats"],
                "sort_key": key
            })

    available.sort(
        key=lambda item: (item["sort_key"], item["time"])
    )

    sections = []
    by_date = {}

    for item in available:
        by_date.setdefault(item["date"], []).append(item)

    for date, items in by_date.items():
        lines = [
            f"📅 {date}"
        ]

        for item in items:
            lines.append(
                f"  {item['time']}｜剩餘 {item['boats']} 艇"
            )

        sections.append("\n".join(lines))

    taipei_time = datetime.now(
        ZoneInfo("Asia/Taipei")
    ).strftime("%Y/%m/%d %H:%M")

    if sections:
        availability_text = "\n\n".join(sections)
    else:
        availability_text = "目前沒有可預約時段。"

    return (
        "🛶 高千穗目前可預約船位\n"
        "━━━━━━━━━━━━━━\n"
        f"{availability_text}\n"
        "━━━━━━━━━━━━━━\n"
        f"更新時間：{taipei_time}"
    )


def main():
    current = asyncio.run(check_calendar())

    # 每次都傳送目前完整可預約清單
    message = build_message(current)
    notify(message)

    # 保留完整狀態，供 Gmail 通知程式讀取
    STATE_FILE.write_text(
        json.dumps(current, ensure_ascii=False, indent=2),
        encoding="utf-8"
    )

    available_count = sum(
        1 for item in current.values()
        if item.get("status") == "available"
    )

    print("檢查完成，共", len(current), "個時段。")
    print("目前可預約時段：", available_count, "個。")


if __name__ == "__main__":
    main()
