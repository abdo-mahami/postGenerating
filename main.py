import datetime
import json
import os
import sys
import traceback

import generate_image
import generate_text
import publisher
import telegram_flow

HISTORY = "history.json"


def load_history():
    try:
        with open(HISTORY, encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return []


def save_history(history, tool, status):
    history.append({
        "date": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="minutes"),
        "tool": tool,
        "status": status,
    })
    with open(HISTORY, "w", encoding="utf-8") as f:
        json.dump(history[-200:], f, ensure_ascii=False, indent=1)


def main():
    history = load_history()
    wait = int(os.environ.get("WAIT_MINUTES") or 60)
    post = None
    try:
        post = generate_text.generate_post(history)
        image = generate_image.build_image(post, "out/post.jpg")
        status = telegram_flow.ask_approval(image, post, wait)
    except Exception as e:  # noqa: BLE001
        traceback.print_exc()
        save_history(history, post["tool"] if post else "-", "failed")
        try:
            telegram_flow.notify(f"⚠️ فشل تشغيل البوت: {e}")
        except Exception:  # noqa: BLE001
            pass
        sys.exit(1)

    print(f"[main] result: {status}")
    save_history(history, post["tool"], status)
    if status == "approved":
        publisher.publish(post, image)


if __name__ == "__main__":
    main()
