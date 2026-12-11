import datetime
import json
import os
import sys
import traceback

import csv_log
import generate_image
import hosting
import instagram
import rotation
import sheet
import slot
import telegram_flow
import writer

HISTORY = "history.json"


def load_history():
    try:
        with open(HISTORY, encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return []


def tell(text):
    """Telegram message that must never crash the run."""
    try:
        telegram_flow.notify(text)
    except Exception:  # noqa: BLE001
        traceback.print_exc()


def run_check_sheet():
    try:
        tools = sheet.load_tools()
    except sheet.SheetError as e:
        print(f"SHEET ERROR: {e}")
        tell(f"⚠️ Sheet check failed: {e}")
        return
    problems, warnings = sheet.check_report(tools)
    lines = [f"📋 Sheet check: {len(tools)} tools, {len(problems)} problem(s), {len(warnings)} warning(s)."]
    if problems:
        lines += ["", "Problems (fix these):"] + [f"• {p}" for p in problems]
    if warnings:
        lines += ["", "Warnings:"] + [f"• {w}" for w in warnings]
    if not problems and not warnings:
        lines.append("Everything looks good.")
    print("\n".join(lines))
    tell("\n".join(lines))


def post_to_instagram(post, ig_image, dry):
    try:
        url = hosting.upload_image(ig_image)
        link = instagram.publish_image(url, post, dry_run=dry)
    except Exception as e:  # noqa: BLE001
        traceback.print_exc()
        tell(f"⚠️ Instagram publishing failed: {e}\n\nYou can post manually with the file above.")
        return
    try:
        if dry:
            tell("🧪 Dry run OK: Instagram accepted the image and caption. Nothing was published.")
        else:
            csv_log.set_last_instagram(link)
            tell(f"📸 Published on Instagram:\n{link}")
    except Exception:  # noqa: BLE001
        traceback.print_exc()


def main():
    if (os.environ.get("RUN_MODE") or "post") == "check-sheet":
        return run_check_sheet()

    history = load_history()
    trigger = os.environ.get("RUN_TRIGGER") or "manual"
    run, reason, slot_id, loud = slot.should_run(trigger, history)  # also blocks posting at night / when very late
    print(f"[slot] trigger={trigger} -> {'RUN' if run else 'SKIP'}: {reason}")
    if not run:
        if loud:
            tell(f"⏭ Skipped a post: the run {reason}.")
        return

    dry = os.environ.get("IG_DRY_RUN", "").lower() == "true"  # dry run = a test: nothing is saved, nothing is published
    wait = int(os.environ.get("WAIT_MINUTES") or 60)
    max_attempts = int(os.environ.get("MAX_ATTEMPTS") or 5)

    def save_history(tool, status, extra=None):
        if dry:
            return
        entry = {"date": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="minutes"),
                 "tool": tool, "status": status}
        if slot_id:
            entry["slot"] = slot_id
        entry.update(extra or {})
        history.append(entry)
        with open(HISTORY, "w", encoding="utf-8") as f:
            json.dump(history[-300:], f, ensure_ascii=False, indent=1)

    def save_state():
        if not dry:
            rotation.save(state)

    try:
        tools = sheet.load_tools()
    except sheet.SheetError as e:
        tell(f"⚠️ Cannot post: {e}")
        sys.exit(1)
    by_name = {t["name"]: t for t in tools}

    state = rotation.load()
    for notice in rotation.sync(state, [t["name"] for t in tools], slot.now_local().strftime("%Y-%m")):
        tell(notice)
    save_state()

    current = rotation.next_tool(state)
    save_state()
    if current is None:
        tell("⚠️ No tool left to post.")
        return

    variation, rejected = 0, []
    for attempt in range(1, max_attempts + 1):
        tool = by_name[current]
        post = None
        try:
            post = writer.generate(tool, history, state["pass"], variation, rejected)
            logo = sheet.logo_path(tool["name"])
            image = generate_image.build_image(post, "out/post.jpg", logo, state["pass"], variation)
            pos, total = rotation.position(state)
            header = f"🧰 {tool['name']} · pass {state['pass']} · {pos}/{total}"
            if variation:
                header += f" · version {variation + 1}"
            if dry:
                header += " · TEST RUN"
            if not logo:
                header += f"\n⚠️ Logo not found (expected logos/{tool['name'].replace(' ', '_')}.png). A letter badge was used."
            status = telegram_flow.ask_approval(image, post, header, wait)
        except Exception as e:  # noqa: BLE001
            traceback.print_exc()
            save_history(post["tool"] if post else current, "failed")
            tell(f"⚠️ Bot run failed: {e}\n\nIf the backup run starts within the allowed window, it will try again.")
            sys.exit(1)

        print(f"[main] attempt {attempt}: {current} -> {status}")
        if status == "approved":
            rotation.mark_done(state, current)
            save_state()
            save_history(current, "approved", {"pass": state["pass"], "hook": post["hook"], "caption_head": post["caption"][:700]})
            if not dry:
                csv_log.add_post(post)
            try:
                telegram_flow.send_final(os.path.splitext(image)[0] + ".png", post)
            except Exception as e:  # noqa: BLE001
                traceback.print_exc()
                tell(f"⚠️ Approved, but sending the file failed: {e}")
            if instagram.enabled():
                post_to_instagram(post, image, dry)
            return
        if status == "timeout":
            save_history(current, "timeout")
            return
        if status == "rewrite":
            save_history(current, "declined", {"action": "rewrite"})
            rejected.append(post)
            variation += 1
            continue
        if status == "skip":
            save_history(current, "declined", {"action": "skip"})
            rotation.mark_skipped(state, current)
            save_state()
            current = rotation.next_tool(state, allow_new_pass=False)
            save_state()
            variation, rejected = 0, []
            if current is None:
                tell("⏭ No other tool is left in this pass. Nothing was posted for this slot.")
                return

    tell(f"🛑 {max_attempts} versions without approval. Stopping until the next slot.")


if __name__ == "__main__":
    main()
