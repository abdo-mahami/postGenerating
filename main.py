import datetime
import json
import os
import sys
import traceback

import csv_log
import generate_image
import generate_text
import publisher
import sources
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
    if os.environ.get("RUN_MODE") == "check-tools":
        sources.check_all(generate_text.TOOLS)
        return
    history = load_history()
    wait = int(os.environ.get("WAIT_MINUTES") or 60)          # wait per post
    max_attempts = int(os.environ.get("MAX_ATTEMPTS") or 5)   # 1 post + regenerations
    declined_tools = []

    for attempt in range(1, max_attempts + 1):
        post = None
        try:
            post = generate_text.generate_post(history, exclude=declined_tools)
            image = generate_image.build_image(post, "out/post.jpg")
            status = telegram_flow.ask_approval(image, post, wait, attempt, max_attempts)
        except Exception as e:  # noqa: BLE001
            traceback.print_exc()
            save_history(history, post["tool"] if post else "-", "failed")
            try:
                telegram_flow.notify(f"⚠️ Bot run failed: {e}")
            except Exception:  # noqa: BLE001
                pass
            sys.exit(1)

        print(f"[main] attempt {attempt}: {status}")
        save_history(history, post["tool"], status)

        if status == "approved":
            csv_log.add_post(post)  # saved first, even if sending the final message fails
            try:
                telegram_flow.send_final(os.path.splitext(image)[0] + ".png", post)
            except Exception as e:  # noqa: BLE001
                traceback.print_exc()
                try:
                    telegram_flow.notify(f"⚠️ Approved and logged, but sending the file failed: {e}")
                except Exception:  # noqa: BLE001
                    pass
            publisher.publish(post, image)
            return
        if status == "timeout":
            return
        declined_tools.append(post["tool"])  # declined: try again with a different tool

    try:
        telegram_flow.notify(f"🛑 {max_attempts} posts declined in a row. Stopping until the next scheduled run.")
    except Exception:  # noqa: BLE001
        pass


if __name__ == "__main__":
    main()
