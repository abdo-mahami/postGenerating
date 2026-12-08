"""Fetch the text of a tool's official website so the AI can only use real information.
Order: direct download first, then the free Jina Reader fallback (handles JS-heavy / bot-blocked sites)."""
import difflib
import re
import time
from html.parser import HTMLParser

import requests

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")
MIN_CHARS = 600      # less than this = page is empty / blocked / JS-only
MAX_CHARS = 12000    # what we hand to the model


class SourceError(Exception):
    pass


class _TextExtractor(HTMLParser):
    SKIP = {"script", "style", "noscript", "svg", "template", "iframe"}

    def __init__(self):
        super().__init__()
        self.parts, self._skip = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self._skip += 1
        elif tag == "meta":
            a = dict(attrs)
            if (a.get("name") or a.get("property") or "").lower() in ("description", "og:description") and a.get("content"):
                self.parts.append(a["content"].strip())

    def handle_endtag(self, tag):
        if tag in self.SKIP and self._skip:
            self._skip -= 1

    def handle_data(self, data):
        if not self._skip:
            s = data.strip()
            if s:
                self.parts.append(s)


def norm(s):
    """Lowercase, keep letters/digits (Arabic included), collapse everything else to single spaces."""
    return re.sub(r"\s+", " ", re.sub(r"[^\w]+", " ", s.lower())).strip()


def supports(evidence, source, threshold=0.88):
    """True if the quote really appears in the source. Tolerates one slipped word in a longer quote
    (small free models often miscopy a word) but not invented text."""
    ev = norm(evidence).split()
    if not 5 <= len(ev) <= 40:
        return False
    src = norm(source).split()
    if " ".join(ev) in " ".join(src):
        return True
    ev_set, n = set(ev), len(ev)
    for i, w in enumerate(src):
        if w not in ev_set:
            continue
        for ln in (n - 1, n, n + 1):
            win = src[i:i + ln]
            if len(win) >= n - 1 and difflib.SequenceMatcher(None, ev, win, autojunk=False).ratio() >= threshold:
                return True
    return False


def _direct(url):
    r = requests.get(url, headers={"User-Agent": UA, "Accept-Language": "en-US,en;q=0.9"}, timeout=20)
    if r.status_code != 200 or "html" not in r.headers.get("content-type", "").lower():
        raise SourceError(f"direct fetch HTTP {r.status_code}")
    p = _TextExtractor()
    p.feed(r.text)
    return "\n".join(p.parts)


def _jina(url):
    r = requests.get("https://r.jina.ai/" + url, headers={"User-Agent": UA}, timeout=60)
    if r.status_code != 200:
        raise SourceError(f"reader fetch HTTP {r.status_code}")
    return r.text


def fetch_source(url, tool_name):
    errors = []
    for label, fn in (("direct", _direct), ("reader", _jina)):
        try:
            text = fn(url)
        except SourceError as e:
            errors.append(str(e))
            continue
        except requests.RequestException as e:
            errors.append(f"{label} {type(e).__name__}")
            continue
        if len(text) < MIN_CHARS:
            errors.append(f"{label} page too short ({len(text)} chars)")
            continue
        first_word = norm(tool_name.split()[0])
        if first_word and first_word not in norm(text):
            errors.append(f"{label} page never mentions '{tool_name}'")
            continue
        print(f"[source] {tool_name}: OK via {label} ({len(text)} chars)")
        return text[:MAX_CHARS]
    raise SourceError("; ".join(errors))


def check_all(tools):
    """Manual health check of every tool link (RUN_MODE=check-tools)."""
    ok, bad = [], []
    for name, url in tools.items():
        try:
            fetch_source(url, name)
            ok.append(name)
        except SourceError as e:
            bad.append((name, url, str(e)))
        time.sleep(4)  # stay under the free reader rate limit
    print("\n===== TOOL LINK CHECK =====")
    print(f"OK ({len(ok)}): {', '.join(ok)}")
    print(f"FAILED ({len(bad)}):")
    for name, url, why in bad:
        print(f"  - {name} {url}\n      {why}")
    return ok, bad
