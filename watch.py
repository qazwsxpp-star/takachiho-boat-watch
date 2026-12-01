
import asyncio
import json
import os
import re
import urllib.request
from datetime import datetime, date
from zoneinfo import ZoneInfo
from pathlib import Path
from playwright.async_api import async_playwright

URL = "https://eipro.jp/takachiho1/eventCalendars/index"
STATE_FILE = Path("state.json")

# 要監控的日期
TARGET_DATES = [
    "2026/12/06",
    "2026/12/07",
    "2026/12/08",
]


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


def parse_date(value):
    match = re.search(r"(\d{4})[/-](\d{1,2})[/-](\d{1,2})", value or "")
    if not match:
        return None

    try:
        return date(
            int(match.group(1)),
            int(match.group(2)),
            int(match.group(3))
        )
    except ValueError:
        return None


async def check_calendar():
    results = {}

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page()

        try:
            print("開啟高千穗預約網站...")

            await page.goto(
                URL,
                wait_until="domcontentloaded",
                timeout=60000
            )

            await page.wait_for_timeout(8000)

            # 自動讀取官網目前所有週次選項
            dropdowns = await page.locator("select").evaluate_all("""
            selects => selects.map((select, index) => ({
                index: index,
                options: Array.from(select.options).map(option => ({
                    value: option.value,
                    text: option.textContent.trim()
                }))
            }))
            """)

            week_options = []

            for dropdown in dropdowns:
                for option in dropdown["options"]:
                    option_date = parse_date(option["value"])

                    if option_date:
                        week_options.append({
                            "select_index": dropdown["index"],
                            "value": option["value"],
                            "date": option_date
                        })

            if not week_options:
                raise RuntimeError("官網沒有找到可辨識的週次選項")

            print("官網目前週次選項：")

            for option in week_options:
                print(option["value"])

            # 自動判斷每個目標日期應使用哪個週次
            week_targets = {}

            for target in TARGET_DATES:
                target_date = parse_date(target)

                if not target_date:
                    raise RuntimeError(f"目標日期格式錯誤：{target}")

                candidates = [
                    option for option in week_options
                    if 0 <= (target_date - option["date"]).days <= 6
                ]

                if not candidates:
                    raise RuntimeError(
                        f"官網目前找不到涵蓋 {target} 的週次"
                    )

                # 選擇最接近目標日期、且不晚於目標日期的週次
                selected = max(
                    candidates,
                    key=lambda item: item["date"]
                )

                key = (
                    selected["select_index"],
                    selected["value"]
                )

                week_targets.setdefault(key, []).append(target)

            # 逐週抓取目標日期的船位
            for (select_index, week_value), dates in week_targets.items():

                selector = page.locator("select").nth(select_index)

                await selector.select_option(value=week_value)
                await page.wait_for_timeout(8000)

                print("目前選擇週次：", week_value)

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

                for target in dates:
                    target_date = parse_date(target)

                    day_events = []

                    for event in events:
                        event_date = parse_date(event["date"])

                        if event_date == target_date:
                            day_events.append(event)

                    if not day_events:
                        raise RuntimeError(
                            f"{target} 沒有讀到日曆資料，停止更新狀態"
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

        finally:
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
            date_text = key[:10].replace("-", "/")

            available.append({
                "date": date_text,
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

    for date_text, items in by_date.items():
        lines = [f"📅 {date_text}"]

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

    # 只有成功抓取資料才會更新狀態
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
