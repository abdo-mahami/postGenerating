"""Append approved posts to posts.csv (opens fine in Excel / Google Sheets, Arabic included)."""
import csv
import datetime
import os

CSV_PATH = "posts.csv"


def _now():
    try:
        from zoneinfo import ZoneInfo
        return datetime.datetime.now(ZoneInfo("Africa/Algiers"))
    except Exception:  # noqa: BLE001
        return datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=1)))


def add_post(post, path=CSV_PATH):
    is_new = not os.path.exists(path) or os.path.getsize(path) == 0
    # utf-8-sig writes the BOM only on a new file, so Excel shows Arabic correctly
    with open(path, "a", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        if is_new:
            w.writerow(["date", "tool", "title"])
        w.writerow([_now().strftime("%Y-%m-%d %H:%M"), post["tool"], post["title"]])
