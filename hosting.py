"""Put the Instagram image on a public URL (Meta downloads it from there).

Uses your own PUBLIC GitHub repo: the image is committed to a branch called `media`.
Each upload is a brand-new commit with no parents (force-updated), so old images are
dropped and the repo never grows."""
import base64
import os
import secrets
import time

import requests

BRANCH = "media"


class HostingError(Exception):
    pass


def _gh(method, path, **kw):
    repo = os.environ.get("GITHUB_REPOSITORY")
    token = os.environ.get("GITHUB_TOKEN")
    if not repo or not token:
        raise HostingError("GITHUB_REPOSITORY / GITHUB_TOKEN missing (this only works inside GitHub Actions)")
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
               "X-GitHub-Api-Version": "2022-11-28"}
    try:
        r = requests.request(method, f"https://api.github.com/repos/{repo}{path}", headers=headers, timeout=60, **kw)
    except requests.RequestException as e:
        raise HostingError(f"GitHub network error ({type(e).__name__})") from None
    return r


def upload_image(path):
    """Returns the public raw URL of the uploaded JPEG."""
    repo = os.environ.get("GITHUB_REPOSITORY", "")
    name = f"ig-{time.strftime('%Y%m%d-%H%M%S')}-{secrets.token_hex(3)}.jpg"  # ASCII only, unique
    with open(path, "rb") as f:
        content = base64.b64encode(f.read()).decode()

    r = _gh("POST", "/git/blobs", json={"content": content, "encoding": "base64"})
    if r.status_code != 201:
        raise HostingError(f"blob upload failed: HTTP {r.status_code} {r.text[:200]}")
    blob = r.json()["sha"]

    r = _gh("POST", "/git/trees", json={"tree": [{"path": name, "mode": "100644", "type": "blob", "sha": blob}]})
    if r.status_code != 201:
        raise HostingError(f"tree failed: HTTP {r.status_code} {r.text[:200]}")
    tree = r.json()["sha"]

    r = _gh("POST", "/git/commits", json={"message": f"Instagram image {name}", "tree": tree, "parents": []})
    if r.status_code != 201:
        raise HostingError(f"commit failed: HTTP {r.status_code} {r.text[:200]}")
    commit = r.json()["sha"]

    # Update the branch; if it doesn't exist yet GitHub answers 404 or 422 -> create it instead.
    r = _gh("PATCH", f"/git/refs/heads/{BRANCH}", json={"sha": commit, "force": True})
    if r.status_code in (404, 422):
        r = _gh("POST", "/git/refs", json={"ref": f"refs/heads/{BRANCH}", "sha": commit})
        if r.status_code == 422:  # "already exists" (created in the meantime): update it
            r = _gh("PATCH", f"/git/refs/heads/{BRANCH}", json={"sha": commit, "force": True})
    if r.status_code not in (200, 201):
        raise HostingError(f"branch update failed: HTTP {r.status_code} {r.text[:200]}")

    url = f"https://raw.githubusercontent.com/{repo}/{BRANCH}/{name}"
    _wait_until_public(url)
    return url


def _wait_until_public(url, tries=12):
    for _ in range(tries):
        try:
            r = requests.get(url, timeout=20)
            if r.status_code == 200 and r.headers.get("content-type", "").startswith("image/"):
                return
            if r.status_code == 404:
                last = "404 (is the repository public?)"
            else:
                last = f"HTTP {r.status_code}, type {r.headers.get('content-type')}"
        except requests.RequestException as e:
            last = type(e).__name__
        time.sleep(5)
    raise HostingError(f"image URL is not reachable publicly: {last}")
