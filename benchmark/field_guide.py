"""Persian interactive observation of a single sealed Telegram recommendation."""

import math
import sys
import time

from benchmark import field

ANSWERS = {
    "1": "fresh-message",
    "2": "failed",
    "3": "network-outage",
    "4": "unconfirmed",
    "0": "cancelled",
}
DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")


def _say(message, **kwargs):
    print(message, file=sys.stderr, flush=True, **kwargs)


def _wait_for(sealed, minutes, wait):
    start, end = field.WINDOWS[minutes]
    target = sealed + 60 * minutes
    wall, steady = time.time(), time.monotonic()
    if wall > sealed + end:
        _say("مهلت این نوبت تمام شد. نتیجه‌ای ثبت نشد.")
        raise ValueError("Outside the registered independent observation window")
    if wall >= sealed + start:
        return
    if not wait:
        _say(
            f"تا باز شدن این نوبت {math.ceil(sealed + start - wall)} ثانیه مانده است. برای انتظار از --wait استفاده کنید."
        )
        raise ValueError("Outside the registered independent observation window")
    _say("برای لغو پیش از شروع Ctrl+C بزنید.")
    while True:
        now = time.time()
        if abs((now - wall) - (time.monotonic() - steady)) > 2:
            raise ValueError("Clock changed during client attempt")
        remaining = target - now
        if remaining <= 0:
            _say("")
            return
        mins, secs = divmod(math.ceil(remaining), 60)
        _say(f"\rزمان مانده تا آزمون {mins:02d}:{secs:02d}  ", end="")
        time.sleep(min(remaining, 1 if remaining <= 10 else 10))


def guide(db, pair, arm, rank, minutes, *, snapshot_path=None, wait=False):
    """No observation is marked successful without explicit user confirmation."""
    record, endpoint = field.selection(db, pair, arm, rank, minutes)
    if db.execute(
        "SELECT 1 FROM attempts WHERE pair=? AND endpoint=? AND minutes=?", (pair, endpoint, minutes)
    ).fetchone():
        raise ValueError("This endpoint already has an attempt in this window")
    label = "مبنا" if arm == "baseline" else "نسخهٔ جدید"
    _say(f"{label}، رتبهٔ {rank}، نوبت دقیقهٔ {minutes}")
    _say("فقط همان پروکسی را روی شبکهٔ ثبت‌شده بررسی کنید. دریافت پیام پس از ۳۰ ثانیه دیررس است.")
    try:
        _wait_for(record["sealed"], minutes, wait)
    except KeyboardInterrupt:
        _say("انتظار لغو شد. مشاهده‌ای ثبت نشد.")
        return {"started": False, "status": "cancelled"}
    field.begin(db, pair, arm, rank, minutes, snapshot_path=snapshot_path)
    _say("زمان‌سنج شروع شد. برای تأیید، هم پروکسی فعال و هم پیام تازه را در تلگرام بررسی کنید.")
    _say("۱) همین پروکسی فعال بود و پیام تازه رسید\n۲) اتصال یا دریافت پیام ناموفق بود")
    _say("۳) اینترنت قطع شد\n۴) مطمئن نیستم یا پروکسی عوض شد\n۰) لغو")
    try:
        while True:
            _say("شمارهٔ نتیجه را وارد کنید  ", end="")
            answer = input().strip().translate(DIGITS)
            if answer in ANSWERS:
                outcome = ANSWERS[answer]
                break
            _say("فقط یکی از اعداد ۰ تا ۴ را وارد کنید.")
    except (EOFError, KeyboardInterrupt):
        outcome = "cancelled"
    result = field.finish(db, pair, arm, rank, minutes, outcome, same_proxy=outcome == "fresh-message")
    feedback = {
        "fresh-message": "پیام تازه با تأیید شما ثبت شد.",
        "late-message": "پیام دیر رسید و موفقیت به‌موقع محسوب نشد.",
        "failed": "تلاش ناموفق ثبت شد.",
        "cancelled": "لغو شد و نتیجه نامعین ماند.",
        "network-outage": "قطع اینترنت ثبت شد و نتیجه نامعین ماند.",
        "unconfirmed": "نتیجه نامعین ثبت شد.",
    }
    _say(f"{feedback[result['outcome']]} زمان مشاهده {result['elapsed_seconds']:.1f} ثانیه")
    return result
