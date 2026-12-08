"""Publish an image post to Instagram (Instagram API with Unified Login, graph.facebook.com)."""
import os
import time

import requests


class InstagramError(Exception):
    pass


def enabled():
    return bool(os.environ.get("IG_ACCESS_TOKEN", "").strip())


def _base():
    return f"https://graph.facebook.com/{os.environ.get('IG_API_VERSION') or 'v27.0'}"


def _request(method, url, retries=3, **kw):
    for attempt in range(retries):
        try:
            r = requests.request(method, url, timeout=60, **kw)
        except requests.RequestException as e:
            if attempt == retries - 1:
                raise InstagramError(f"network error ({type(e).__name__})") from None
            time.sleep(3 * (attempt + 1))
            continue
        try:
            data = r.json()
        except ValueError:
            data = {}
        if r.status_code >= 500 and attempt < retries - 1:
            time.sleep(3 * (attempt + 1))
            continue
        if r.status_code != 200 or (isinstance(data, dict) and "error" in data):
            err = data.get("error", {}) if isinstance(data, dict) else {}
            raise InstagramError(
                f"HTTP {r.status_code}: {err.get('message') or r.text[:200]} "
                f"(code {err.get('code')}, subcode {err.get('error_subcode')})")
        return data
    raise InstagramError("request failed")


def _account_id(token):
    explicit = os.environ.get("IG_ACCOUNT_ID", "").strip()
    if explicit:
        return explicit
    data = _request("GET", f"{_base()}/me/assigned_instagram_accounts", params={"access_token": token})
    accounts = data.get("data", [])
    if len(accounts) != 1:
        raise InstagramError(f"found {len(accounts)} Instagram accounts for this token; set the IG_ACCOUNT_ID secret")
    return accounts[0]["id"]


def build_caption(post):
    tags = " ".join(f"#{t}" for t in post["hashtags"][:30])
    return f"{post['description']}\n\n{tags}"[:2200]


def build_alt_text(post):
    return (post["headline"] + ". " + " ".join(post["bullets"]))[:1000]


def _wait_finished(token, container_id):
    for _ in range(12):
        data = _request("GET", f"{_base()}/{container_id}", params={"fields": "status_code", "access_token": token})
        status = data.get("status_code")
        if status == "FINISHED":
            return
        if status in ("ERROR", "EXPIRED"):
            raise InstagramError(f"Instagram could not process the image (status {status})")
        time.sleep(5)
    raise InstagramError("Instagram is still processing the image after 60 seconds")


def publish_image(image_url, post, dry_run=False):
    """Returns the post's permalink, or None for a dry run (container created and checked, nothing published)."""
    token = os.environ["IG_ACCESS_TOKEN"].strip()
    ig_id = _account_id(token)
    body = {"image_url": image_url, "caption": build_caption(post), "alt_text": build_alt_text(post), "access_token": token}
    if os.environ.get("IG_AI_LABEL", "").lower() == "true":
        body["is_ai_generated"] = "true"

    container = _request("POST", f"{_base()}/{ig_id}/media", data=body)["id"]
    _wait_finished(token, container)
    if dry_run:
        return None

    media_id = _request("POST", f"{_base()}/{ig_id}/media_publish",
                        data={"creation_id": container, "access_token": token}, retries=1)["id"]
    try:
        info = _request("GET", f"{_base()}/{media_id}", params={"fields": "permalink", "access_token": token})
        return info.get("permalink") or f"(published, media id {media_id})"
    except InstagramError:
        return f"(published, media id {media_id})"
