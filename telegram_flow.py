"""Send the post to Telegram with Approve/Decline buttons and wait for the tap."""
import json
import os
import secrets
import time

import requests


def _cfg():
    return os.environ["TELEGRAM_BOT_TOKEN"], os.environ["TELEGRAM_CHAT_ID"]


def _call(method, payload=None, files=None, timeout=60):
    token, _ = _cfg()
    url = f"https://api.telegram.org/bot{token}/{method}"
    try:
        if files:
            r = requests.post(url, data=payload, files=files, timeout=timeout)
        else:
            r = requests.post(url, json=payload, timeout=timeout)
        data = r.json()
    except requests.RequestException as e:
        raise RuntimeError(f"Telegram {method}: network error ({type(e).__name__})") from None
    if not data.get("ok"):
        raise RuntimeError(f"Telegram {method} failed: {data.get('description')}")
    return data["result"]


def notify(text):
    _, chat = _cfg()
    _call("sendMessage", {"chat_id": chat, "text": text[:4000]})


def build_text(post):
    tags = " ".join(f"#{t}" for t in post["hashtags"])
    return f"📌 {post['title']}\n\n{post['description']}\n\n{tags}"


def _latest_offset():
    updates = _call("getUpdates", {"offset": -1, "timeout": 0})
    return updates[-1]["update_id"] + 1 if updates else 0


def ask_approval(image_path, post, wait_minutes=60):
    """Returns 'approved', 'declined' or 'timeout'."""
    _, chat = _cfg()
    uid = secrets.token_hex(4)
    offset = _latest_offset()

    with open(image_path, "rb") as f:
        _call("sendPhoto", {"chat_id": chat, "caption": post["title"][:1000]}, files={"photo": f}, timeout=120)

    text = build_text(post)
    keyboard = {"inline_keyboard": [[
        {"text": "✅ موافقة", "callback_data": f"a:{uid}"},
        {"text": "❌ رفض", "callback_data": f"d:{uid}"},
    ]]}
    msg = _call("sendMessage", {"chat_id": chat, "text": text, "reply_markup": keyboard})
    msg_id = msg["message_id"]

    deadline = time.time() + wait_minutes * 60
    while time.time() < deadline:
        remaining = int(deadline - time.time())
        try:
            updates = _call(
                "getUpdates",
                {"offset": offset, "timeout": max(1, min(30, remaining)), "allowed_updates": ["callback_query"]},
                timeout=45,
            )
        except RuntimeError as e:
            print(f"[telegram] poll error: {e}")
            time.sleep(5)
            continue

        for u in updates:
            offset = u["update_id"] + 1
            cq = u.get("callback_query")
            if not cq or cq.get("message", {}).get("message_id") != msg_id:
                continue
            action, _, got_uid = cq.get("data", "").partition(":")
            if got_uid != uid or action not in ("a", "d"):
                continue
            status = "approved" if action == "a" else "declined"
            label = "✅ تمت الموافقة" if action == "a" else "❌ تم الرفض"
            try:
                _call("answerCallbackQuery", {"callback_query_id": cq["id"], "text": label})
                _call("editMessageText", {"chat_id": chat, "message_id": msg_id, "text": f"{text}\n\n{label}"})
            except RuntimeError as e:
                print(f"[telegram] edit error: {e}")
            return status

    try:
        _call("editMessageText", {"chat_id": chat, "message_id": msg_id, "text": f"{text}\n\n⌛ انتهت المهلة، تم تجاهل المنشور"})
    except RuntimeError as e:
        print(f"[telegram] edit error: {e}")
    return "timeout"
