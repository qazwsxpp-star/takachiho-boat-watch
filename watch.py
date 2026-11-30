
import asyncio
import json
import os
import re
import ssl
import smtplib
import urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo
from email.message import EmailMessage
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


def email_notice(message):
    user = os.environ.get("EMAIL_USER")
    password = os.environ.get("EMAIL_APP_PASSWORD")
    recipients = [
        address.strip()
        for address in os.environ.get("EMAIL_TO", "").split(",")
        if address.strip()
    ]

    if not user or not password or not recipients:
        print("Gmail 設定不完整，略過 Email 通知。")
        return

    try:
        mail = EmailMessage()
        mail["Subject"] = "高千穗划船船位通知"
        mail["From"] = user
        mail["To"] = ", ".join(recipients)
        mail.set_content(message)

        context = ssl.create_default_context()

        with smtplib.SMTP(
            "smtp.gmail.com",
            587,
            timeout=30
        ) as server:
            server.ehlo()
            server.starttls(context=context)
            server.ehlo()
            server.login(user, password)
            server.send_message(mail)

        print("Gmail 傳送成功")

    except Exception as error:
        print(
            "Gmail 傳送失敗："
            + type(error).__name__
            + ": "
            + str(error)
        )


def notify(message):
    try:
        telegram(message)
        print("Telegram 傳送成功")
    except Exception as error:
        print("Telegram 傳送失敗：", error)

    email_notice(message)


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


def main():
    current = asyncio.run(check_calendar())

    previous = {}

    if STATE_FILE.exists():
        previous = json.loads(
            STATE_FILE.read_text(encoding="utf-8")
        )

    if not previous:
        message = (
            "🛶 高千穗划船監控已啟動\n"
            "━━━━━━━━━━━━━━\n"
            "已建立第一次檢查基準。\n"
            "之後有新船位、數量變動或售完時，"
            "會彙整成一則通知。"
        )

        notify(message)
        print("第一次執行：建立基準。")

    else:
        new_available = []
        changed = []
        closed = []

        for key, item in current.items():
            old = previous.get(key, {})

            status = item["status"]
            old_status = old.get("status")

            date = key[:10]
            time = item["time"]

            if status == "available":

                if old_status != "available":
                    new_available.append(
                        f"📅 {date}  {time}\n"
                        f"   剩餘：{item['boats']} 艇"
                    )

                elif old.get("boats") != item["boats"]:
                    changed.append(
                        f"📅 {date}  {time}\n"
                        f"   剩餘：{item['boats']} 艇"
                    )

            elif old_status == "available" and status == "closed":
                closed.append(
                    f"📅 {date}  {time}"
                )

        sections = []

        if new_available:
            sections.append(
                "🟢 新增可預約船位\n"
                + "\n".join(new_available)
            )

        if changed:
            sections.append(
                "🔔 船位數量變動\n"
                + "\n".join(changed)
            )

        if closed:
            sections.append(
                "🔴 已售完／截止\n"
                + "\n".join(closed)
            )

        if sections:
            taipei_time = datetime.now(
                ZoneInfo("Asia/Taipei")
            ).strftime("%H:%M")

            total = (
                len(new_available)
                + len(changed)
                + len(closed)
            )

            message = (
                "🛶 高千穗船位更新\n"
                "━━━━━━━━━━━━━━\n"
                + "\n\n".join(sections)
                + "\n\n━━━━━━━━━━━━━━\n"
                + f"本次共 {total} 個時段變動\n"
                + f"更新時間：{taipei_time}"
            )

            notify(message)

        else:
            print("本次沒有船位變動，不發送通知。")

    STATE_FILE.write_text(
        json.dumps(current, ensure_ascii=False, indent=2),
        encoding="utf-8"
    )

    print("檢查完成，共", len(current), "個時段。")


if __name__ == "__main__":
    main()
