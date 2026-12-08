"""Append approved posts to posts.csv (opens fine in Excel / Google Sheets, Arabic included)."""
import csv
import datetime
import os

CSV_PATH = "posts.csv"
HEADER = ["date", "tool", "title", "link", "instagram"]


def _now():
    try:
        from zoneinfo import ZoneInfo
        return datetime.datetime.now(ZoneInfo("Africa/Algiers"))
    except Exception:  # noqa: BLE001
        return datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=1)))


def _read(path):
    with open(path, newline="", encoding="utf-8-sig") as f:
        return list(csv.reader(f))


def _write(path, rows):
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        csv.writer(f).writerows(rows)


def _migrate(path):
    """Older files lack some columns: add them, keep old rows."""
    rows = _read(path)
    if not rows:
        return
    missing = [c for c in HEADER if c not in rows[0]]
    if missing:
        rows[0] += missing
        rows[1:] = [r + [""] * (len(rows[0]) - len(r)) for r in rows[1:]]
        _write(path, rows)


def add_post(post, path=CSV_PATH):
    is_new = not os.path.exists(path) or os.path.getsize(path) == 0
    if not is_new:
        _migrate(path)
    # utf-8-sig writes the BOM only on a new file, so Excel shows Arabic correctly
    with open(path, "a", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        if is_new:
            w.writerow(HEADER)
        w.writerow([_now().strftime("%Y-%m-%d %H:%M"), post["tool"], post["title"], post.get("link", ""), ""])


def set_last_instagram(url, path=CSV_PATH):
    """Fill the 'instagram' cell of the most recent row."""
    rows = _read(path)
    if len(rows) < 2 or "instagram" not in rows[0]:
        return
    idx = rows[0].index("instagram")
    rows[-1] += [""] * (len(rows[0]) - len(rows[-1]))
    rows[-1][idx] = url
    _write(path, rows)
