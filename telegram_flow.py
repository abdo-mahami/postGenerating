"""Telegram: approval buttons, regeneration support, and the final package
(lossless file + copy buttons + app links)."""
import html
import json
import os
import re
import secrets
import time

import requests

# ---- button / status texts (edit freely) ----
APPROVE = "✅ Approve"
DECLINE = "❌ Decline"
S_APPROVED = "✅ Approved"
S_DECLINED = "❌ Declined"
S_RETRY = "🔄 Generating a new post…"
S_TIMEOUT = "⌛ Time's up, post ignored"

# Telegram buttons only accept web links. These open the app on most phones.
PINTEREST_URL = os.environ.get("PINTEREST_URL") or "https://www.pinterest.com/pin-builder/"
INSTAGRAM_URL = os.environ.get("INSTAGRAM_URL") or "https://www.instagram.com/"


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


def _hashtags(post):
    return " ".join(f"#{t}" for t in post["hashtags"])


def build_text(post, header="", evidence=False):
    head = f"{header}\n\n" if header else ""
    text = f"{head}📌 {post['title']}\n\n{post['description']}\n\n{_hashtags(post)}"
    if evidence and post.get("evidence"):
        quotes = "\n".join(f"• “{q}”" for q in post["evidence"])
        text += f"\n\n🔎 Evidence quoted from the official site ({len(post['evidence'])}/3 verified):\n{quotes}"
    return text


def _latest_offset():
    updates = _call("getUpdates", {"offset": -1, "timeout": 0})
    return updates[-1]["update_id"] + 1 if updates else 0


def ask_approval(image_path, post, wait_minutes=60, attempt=1, max_attempts=1):
    """Send the post and wait. Returns 'approved', 'declined' or 'timeout'."""
    _, chat = _cfg()
    uid = secrets.token_hex(4)
    offset = _latest_offset()

    with open(image_path, "rb") as f:
        _call("sendPhoto", {"chat_id": chat, "caption": post["title"][:1000]}, files={"photo": f}, timeout=120)

    header = f"🔄 New version ({attempt}/{max_attempts})" if attempt > 1 else ""
    text = build_text(post, header, evidence=True)
    keyboard = {"inline_keyboard": [[
        {"text": APPROVE, "callback_data": f"a:{uid}"},
        {"text": DECLINE, "callback_data": f"d:{uid}"},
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
            if action == "a":
                status, label = "approved", S_APPROVED
            else:
                status = "declined"
                label = f"{S_DECLINED}\n{S_RETRY}" if attempt < max_attempts else S_DECLINED
            try:
                _call("answerCallbackQuery", {"callback_query_id": cq["id"], "text": label.split("\n")[0]})
                _call("editMessageText", {"chat_id": chat, "message_id": msg_id, "text": f"{text}\n\n{label}"})
            except RuntimeError as e:
                print(f"[telegram] edit error: {e}")
            return status

    try:
        _call("editMessageText", {"chat_id": chat, "message_id": msg_id, "text": f"{text}\n\n{S_TIMEOUT}"})
    except RuntimeError as e:
        print(f"[telegram] edit error: {e}")
    return "timeout"


def _copy_button(label, value):
    value = (value or "").strip()
    # Telegram copy buttons accept 1-256 characters
    return {"text": label, "copy_text": {"text": value[:256]}} if value else None


def send_final(png_path, post, note=""):
    """After approval: lossless file + copy buttons + app links, then the full text to tap-and-copy."""
    _, chat = _cfg()
    slug = re.sub(r"[^A-Za-z0-9]+", "-", post["tool"]).strip("-") or "post"
    fname = f"{slug}-{time.strftime('%Y%m%d-%H%M')}.png"

    row1 = [b for b in (_copy_button("📋 Copy title", post["title"]),
                        _copy_button("🔗 Copy link", post.get("link"))) if b]
    row2 = [b for b in (_copy_button("# Copy hashtags", _hashtags(post)),) if b]
    apps = [{"text": "📌 Open Pinterest", "url": PINTEREST_URL},
            {"text": "📸 Open Instagram", "url": INSTAGRAM_URL}]
    keyboard = {"inline_keyboard": [r for r in (row1, row2) if r] + [apps]}
    caption = f"✅ Ready to post\n\n📌 {post['title']}\n🔗 {post.get('link', '')}"
    if note:
        caption += f"\n\n{note}"

    def send(kb):
        with open(png_path, "rb") as f:
            _call("sendDocument",
                  {"chat_id": chat, "caption": caption[:1000], "reply_markup": json.dumps(kb)},
                  files={"document": (fname, f, "image/png")}, timeout=180)

    try:
        send(keyboard)
    except RuntimeError as e:
        print(f"[telegram] final message with copy buttons failed: {e}")
        send({"inline_keyboard": [apps]})

    # The description is longer than a copy button allows (256 chars), so: tap the block to copy it all.
    try:
        _call("sendMessage", {"chat_id": chat, "parse_mode": "HTML",
                              "text": "📋 Tap the text below to copy it:\n\n<code>" + html.escape(post["description"]) + "</code>"})
    except RuntimeError as e:
        print(f"[telegram] code block failed: {e}")
        _call("sendMessage", {"chat_id": chat, "text": post["description"]})
