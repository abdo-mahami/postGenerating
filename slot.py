"""Slot guard: makes sure each posting slot (11:00 / 18:00 Algeria time) is handled once,
and that a badly delayed run never posts at a strange hour.

Triggers:
  external  = cron-job.org calls the GitHub API at the exact time (primary)
  schedule  = GitHub's own cron (backup, can be late or dropped)
  manual    = you pressed "Run workflow" (always runs, never blocks a slot)
"""
import datetime
import os

SLOTS = os.environ.get("POST_SLOTS", "11:00,18:00")
MAX_LATE_MINUTES = int(os.environ.get("MAX_LATE_MINUTES") or 180)
HANDLED = ("approved", "declined", "timeout")  # 'failed' does not count: a later run may retry


def now_local():
    try:
        from zoneinfo import ZoneInfo
        return datetime.datetime.now(ZoneInfo("Africa/Algiers"))
    except Exception:  # noqa: BLE001
        return datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=1)))


def current_slot(now):
    """The most recent slot at or before 'now' (5 minutes of tolerance for early triggers)."""
    candidates = []
    for day in (0, -1):
        d = (now + datetime.timedelta(days=day)).date()
        for hhmm in SLOTS.split(","):
            h, m = (int(x) for x in hhmm.strip().split(":"))
            candidates.append(datetime.datetime(d.year, d.month, d.day, h, m, tzinfo=now.tzinfo))
    slot = max(c for c in candidates if c <= now + datetime.timedelta(minutes=5))
    late = max(0.0, (now - slot).total_seconds() / 60)
    return slot, late


def should_run(trigger, history, now=None):
    """Returns (run, reason, slot_id, loud). loud=True means 'tell me on Telegram that a slot was missed'."""
    if trigger == "manual":
        return True, "manual run", None, False
    now = now or now_local()
    slot, late = current_slot(now)
    sid = slot.strftime("%Y-%m-%dT%H:%M")
    if any(h.get("slot") == sid and h.get("status") in HANDLED for h in history):
        return False, f"slot {sid} was already handled", sid, False
    if late > MAX_LATE_MINUTES:
        return False, f"started {int(late)} min after the {slot:%H:%M} slot (limit {MAX_LATE_MINUTES})", sid, True
    return True, f"slot {sid}, {int(late)} min after its time", sid, False
