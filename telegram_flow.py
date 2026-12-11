"""Telegram: approval buttons (Approve / Rewrite / Next tool) and the final package."""
import html
import json
import os
import re
import secrets
import time

import requests

APPROVE = "✅ Approve"
REWRITE = "🔄 Rewrite"
NEXT_TOOL = "⏭ Next tool"
LABELS = {"a": ("approved", "✅ Approved"),
          "r": ("rewrite", "🔄 Rewriting this tool…"),
          "s": ("skip", "⏭ Moving to the next tool…")}
S_TIMEOUT = "⌛ Time's up, post ignored"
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


def _latest_offset():
    updates = _call("getUpdates", {"offset": -1, "timeout": 0})
    return updates[-1]["update_id"] + 1 if updates else 0


def ask_approval(image_path, post, header, wait_minutes=60):
    """Returns 'approved', 'rewrite', 'skip' or 'timeout'."""
    _, chat = _cfg()
    uid = secrets.token_hex(4)
    offset = _latest_offset()

    with open(image_path, "rb") as f:
        _call("sendPhoto", {"chat_id": chat, "caption": f"{post['tool']}: {post['hook']}"[:1000]},
              files={"photo": f}, timeout=120)

    text = f"{header}\n\n{post['caption']}"
    keyboard = {"inline_keyboard": [[
        {"text": APPROVE, "callback_data": f"a:{uid}"},
        {"text": REWRITE, "callback_data": f"r:{uid}"},
        {"text": NEXT_TOOL, "callback_data": f"s:{uid}"},
    ]]}
    msg = _call("sendMessage", {"chat_id": chat, "text": text[:4000], "reply_markup": keyboard})
    msg_id = msg["message_id"]

    deadline = time.time() + wait_minutes * 60
    while time.time() < deadline:
        remaining = int(deadline - time.time())
        try:
            updates = _call("getUpdates",
                            {"offset": offset, "timeout": max(1, min(30, remaining)), "allowed_updates": ["callback_query"]},
                            timeout=45)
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
            if got_uid != uid or action not in LABELS:
                continue
            status, label = LABELS[action]
            try:
                _call("answerCallbackQuery", {"callback_query_id": cq["id"], "text": label})
                _call("editMessageText", {"chat_id": chat, "message_id": msg_id, "text": f"{text[:3900]}\n\n{label}"})
            except RuntimeError as e:
                print(f"[telegram] edit error: {e}")
            return status

    try:
        _call("editMessageText", {"chat_id": chat, "message_id": msg_id, "text": f"{text[:3900]}\n\n{S_TIMEOUT}"})
    except RuntimeError as e:
        print(f"[telegram] edit error: {e}")
    return "timeout"


def _copy_button(label, value):
    value = (value or "").strip()
    if len(value) > 256:  # Telegram copy buttons hold at most 256 characters: cut at a word boundary
        value = value[:256].rsplit(" ", 1)[0]
    return {"text": label, "copy_text": {"text": value}} if value else None


def send_final(png_path, post):
    """After approval: lossless file, copy buttons, and the caption as tap-to-copy text."""
    _, chat = _cfg()
    slug = re.sub(r"[^A-Za-z0-9]+", "-", post["tool"]).strip("-") or "post"
    fname = f"{slug}-{time.strftime('%Y%m%d-%H%M')}.png"
    row1 = [b for b in (_copy_button("🔗 Copy link", post.get("link")),
                        _copy_button("# Copy hashtags", _hashtags(post))) if b]
    apps = [{"text": "📸 Open Instagram", "url": INSTAGRAM_URL}]
    keyboard = {"inline_keyboard": [r for r in (row1, apps) if r]}
    caption = f"✅ Approved\n🧰 {post['tool']}\n🔗 {post.get('link', '')}"

    def send(kb):
        with open(png_path, "rb") as f:
            _call("sendDocument", {"chat_id": chat, "caption": caption[:1000], "reply_markup": json.dumps(kb)},
                  files={"document": (fname, f, "image/png")}, timeout=180)

    try:
        send(keyboard)
    except RuntimeError as e:
        print(f"[telegram] final message with copy buttons failed: {e}")
        send({"inline_keyboard": [apps]})

    try:  # the caption is far longer than a copy button allows: tap the block to copy it all
        _call("sendMessage", {"chat_id": chat, "parse_mode": "HTML",
                              "text": "📋 Tap the text below to copy the caption:\n\n<code>" + html.escape(post["caption"]) + "</code>"})
    except RuntimeError as e:
        print(f"[telegram] code block failed: {e}")
        _call("sendMessage", {"chat_id": chat, "text": post["caption"][:4000]})
