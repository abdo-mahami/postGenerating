import datetime
import json
import os
import sys
import traceback

import csv_log
import generate_image
import generate_text
import hosting
import instagram
import publisher
import slot
import sources
import telegram_flow

HISTORY = "history.json"


def load_history():
    try:
        with open(HISTORY, encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return []


def save_history(history, tool, status, slot_id=None):
    entry = {
        "date": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="minutes"),
        "tool": tool,
        "status": status,
    }
    if slot_id:
        entry["slot"] = slot_id
    history.append(entry)
    with open(HISTORY, "w", encoding="utf-8") as f:
        json.dump(history[-200:], f, ensure_ascii=False, indent=1)


def post_to_instagram(post, ig_image):
    dry = os.environ.get("IG_DRY_RUN", "").lower() == "true"
    try:
        url = hosting.upload_image(ig_image)
        link = instagram.publish_image(url, post, dry_run=dry)
    except Exception as e:  # noqa: BLE001
        traceback.print_exc()
        try:
            telegram_flow.notify(f"⚠️ Instagram publishing failed: {e}\n\nYou can post manually with the file above.")
        except Exception:  # noqa: BLE001
            pass
        return
    try:
        if dry:
            telegram_flow.notify("🧪 Dry run OK: Instagram accepted the image and caption. Nothing was published.")
        else:
            csv_log.set_last_instagram(link)
            telegram_flow.notify(f"📸 Published on Instagram:\n{link}")
    except Exception:  # noqa: BLE001
        traceback.print_exc()


def main():
    if os.environ.get("RUN_MODE") == "check-tools":
        sources.check_all(generate_text.TOOLS)
        return
    history = load_history()
    trigger = os.environ.get("RUN_TRIGGER") or "manual"
    run, reason, slot_id, loud = slot.should_run(trigger, history)
    print(f"[slot] trigger={trigger} -> {'RUN' if run else 'SKIP'}: {reason}")
    if not run:
        if loud:
            try:
                telegram_flow.notify(f"⏭ Skipped a post: the run {reason}.")
            except Exception:  # noqa: BLE001
                pass
        return
    wait = int(os.environ.get("WAIT_MINUTES") or 60)          # wait per post
    max_attempts = int(os.environ.get("MAX_ATTEMPTS") or 5)   # 1 post + regenerations
    declined_tools = []

    for attempt in range(1, max_attempts + 1):
        post = None
        try:
            post = generate_text.generate_post(history, exclude=declined_tools)
            image = generate_image.build_image(post, "out/post.jpg")                    # 2:3 Pinterest (+ PNG)
            ig_image = generate_image.build_image(post, "out/instagram.jpg", fmt="ig")  # 4:5 Instagram
            preview = ig_image if instagram.enabled() else image                        # what you approve = what gets posted
            status = telegram_flow.ask_approval(preview, post, wait, attempt, max_attempts)
        except Exception as e:  # noqa: BLE001
            traceback.print_exc()
            save_history(history, post["tool"] if post else "-", "failed", slot_id)
            try:
                telegram_flow.notify(f"⚠️ Bot run failed: {e}")
            except Exception:  # noqa: BLE001
                pass
            sys.exit(1)

        print(f"[main] attempt {attempt}: {status}")
        save_history(history, post["tool"], status, slot_id)

        if status == "approved":
            csv_log.add_post(post)  # saved first, even if sending the final message fails
            try:
                note = "ℹ️ This file is the Pinterest size (1000×1500)." if instagram.enabled() else ""
                telegram_flow.send_final(os.path.splitext(image)[0] + ".png", post, note)
            except Exception as e:  # noqa: BLE001
                traceback.print_exc()
                try:
                    telegram_flow.notify(f"⚠️ Approved and logged, but sending the file failed: {e}")
                except Exception:  # noqa: BLE001
                    pass
            if instagram.enabled():
                post_to_instagram(post, ig_image)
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
