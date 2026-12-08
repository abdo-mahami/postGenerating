"""Append approved posts to posts.csv (opens fine in Excel / Google Sheets, Arabic included)."""
import csv
import datetime
import os

CSV_PATH = "posts.csv"
HEADER = ["date", "tool", "title", "link"]


def _now():
    try:
        from zoneinfo import ZoneInfo
        return datetime.datetime.now(ZoneInfo("Africa/Algiers"))
    except Exception:  # noqa: BLE001
        return datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=1)))


def _migrate(path):
    """Old files had no 'link' column: add it, keep old rows."""
    with open(path, newline="", encoding="utf-8-sig") as f:
        rows = list(csv.reader(f))
    if rows and "link" not in rows[0]:
        rows[0].append("link")
        rows[1:] = [r + [""] * (len(rows[0]) - len(r)) for r in rows[1:]]
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            csv.writer(f).writerows(rows)


def add_post(post, path=CSV_PATH):
    is_new = not os.path.exists(path) or os.path.getsize(path) == 0
    if not is_new:
        _migrate(path)
    # utf-8-sig writes the BOM only on a new file, so Excel shows Arabic correctly
    with open(path, "a", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        if is_new:
            w.writerow(HEADER)
        w.writerow([_now().strftime("%Y-%m-%d %H:%M"), post["tool"], post["title"], post.get("link", "")])
