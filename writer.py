"""Turns one row of tools.csv into an Instagram post (image texts + long caption) with Gemini.
The sheet is treated as 100% accurate: the model rewrites it in its own words and adds nothing."""
import json
import os
import re
import time

import requests

MODEL = os.environ.get("GEMINI_MODEL") or "gemini-3.5-flash-lite"
FALLBACKS = [m.strip() for m in (os.environ.get("GEMINI_FALLBACK_MODELS") or "").split(",") if m.strip()]
LANGUAGE = os.environ.get("POST_LANGUAGE") or "Modern Standard Arabic (simple, natural, direct)"
BASE_TAGS = [t.strip().lstrip("#") for t in (os.environ.get("BASE_HASHTAGS") or "").split(",") if t.strip()]
LINK_LABEL = "الرابط:" if "arab" in LANGUAGE.lower() else "Link:"
MAX_CAPTION = 2150  # Instagram allows 2,200

# A different angle for every pass / rewrite, so repeated posts about a tool do not look alike.
ANGLES = [
    "Open with the single biggest benefit for students, then walk through everything else the tool does.",
    "Group the blocks by what the student gets done (understand, organise, write, revise, present), using only what the description supports.",
    "Open with a bold, confident statement of what the tool gives a student, then list everything it can do.",
    "Group the blocks by moments in a student's week (in class, while studying, before exams, for projects), using only what the description supports.",
    "Open with a short direct question to the student that the tool answers, then cover everything it can do.",
    "Lead with the most surprising or most powerful capability, then cover the rest from most to least useful.",
]

PROMPT = """You are the best Instagram copywriter in the education niche, the best in this industry. Your posts make students stop scrolling, understand in seconds what a tool does for them, and save the post.

TASK
Write one Instagram post about the tool below. Write it in: <<LANGUAGE>>. Keep the tool name in English. Talk to the student directly.

TOOL: <<NAME>>
OFFICIAL LINK: <<LINK>>

DESCRIPTION (100% accurate, your only source):
\"\"\"
<<DESCRIPTION>>
\"\"\"

RULES
- Use ONLY facts from the description. Rewrite everything in your own words; never copy sentences. Do not invent features, numbers, prices, ratings or comparisons.
- Cover ALL the things this tool can do for students. Group them into 2 to 4 blocks, each with a short heading. Each point is one concrete thing the tool does plus what the student gains, in one short line.
- If the tool has a huge, powerful benefit for students, put it first (in the hook and the intro) and state it with confidence.
- Never write long paragraphs. Short lines, scannable, easy to read on a phone.
- Almost no emojis: none in the hook, teaser, headings or points, and at most 2 in the whole caption. Avoid hype clichés and anything that sounds machine-written ("revolutionary", "game-changer", "unlock your potential", "in today's fast-paced world").
- The post follows this structure (the code assembles it): tool name, intro, blocks, link, a call to follow the page, hashtags.

ANGLE FOR THIS VERSION: <<ANGLE>>
<<PREVIOUS>>
Return ONLY a JSON object:
{
  "hook": "headline shown on the image, max 45 characters, punchy, specific to this tool",
  "teaser": "one short line for the image, max 80 characters, that tells the reader the full details are in the caption",
  "intro": "1 or 2 short lines, max 200 characters in total, leading with the strongest benefit",
  "sections": [ {"heading": "max 30 characters", "points": ["2 to 4 short points, each max 110 characters"]} ],
  "cta": "1 or 2 short lines inviting the student to follow the page for more AI tools that help students",
  "hashtags": ["8 to 12 hashtags without the # sign, mixing Arabic and English, relevant to students and AI tools"]
}
"""

_EMOJI = re.compile("[\U0001F000-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF\uFE0F]")


class GeminiError(Exception):
    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status


def _call_gemini(model, prompt):
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    headers = {"x-goog-api-key": os.environ["GEMINI_API_KEY"], "Content-Type": "application/json"}
    body = {"contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0.8, "responseMimeType": "application/json"}}
    try:
        r = requests.post(url, headers=headers, json=body, timeout=120)
    except requests.RequestException as e:
        raise GeminiError(f"network error ({type(e).__name__})", None) from None
    if r.status_code != 200:
        raise GeminiError(f"Gemini HTTP {r.status_code}: {r.text[:200]}", r.status_code)
    return r.json()["candidates"][0]["content"]["parts"][0]["text"]


RETRY_DELAYS = (10, 20, 40, 60, 90)  # about 3.7 minutes of patience per model for 503 / 429 spikes


def _ask(prompt):
    last = None
    for model in [MODEL] + FALLBACKS:
        for i in range(len(RETRY_DELAYS) + 1):
            try:
                return _call_gemini(model, prompt)
            except GeminiError as e:
                last = e
                retryable = e.status in (None, 429, 500, 502, 503, 504)
                print(f"[writer] {model} attempt {i + 1}: {e}")
                if not retryable:
                    break  # e.g. 400 / 403: try the next model
                if i < len(RETRY_DELAYS):
                    time.sleep(RETRY_DELAYS[i])
    raise RuntimeError(f"Gemini failed: {last}")


def _parse(text):
    return json.loads(re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.M).strip())


def _clean(s):
    return re.sub(r"\s+", " ", _EMOJI.sub("", str(s))).strip()


def _keep_emoji(s, budget):
    out = []
    for ch in str(s):
        if _EMOJI.match(ch):
            if budget > 0 and ch != "\uFE0F":
                out.append(ch)
                budget -= 1
        else:
            out.append(ch)
    return re.sub(r"[ \t]+", " ", "".join(out)).strip(), budget


def _hashtags(raw_tags):
    seen, out = set(), []
    for t in list(raw_tags) + BASE_TAGS:
        t = re.sub(r"[^\w]+", "_", str(t).strip().lstrip("#")).strip("_")
        if t and t.lower() not in seen:
            seen.add(t.lower())
            out.append(t)
    return out[:15]


def _build(tool, raw):
    hook, teaser = _clean(raw["hook"]), _clean(raw["teaser"])
    if not 3 <= len(hook) <= 70:
        raise ValueError(f"hook length {len(hook)}")
    if not 3 <= len(teaser) <= 110:
        raise ValueError(f"teaser length {len(teaser)}")
    sections = []
    for s in raw["sections"][:4]:
        heading = _clean(s["heading"])
        points = [p for p in (_clean(p) for p in s["points"]) if p][:4]
        if heading and points:
            sections.append((heading, points))
    if len(sections) < 2:
        raise ValueError("fewer than 2 usable sections")

    budget = 2
    intro, budget = _keep_emoji(raw["intro"], budget)
    cta, budget = _keep_emoji(raw["cta"], budget)
    if not intro or not cta:
        raise ValueError("empty intro or cta")
    tags = _hashtags(raw.get("hashtags", []))
    tag_line = " ".join(f"#{t}" for t in tags)

    lines = [tool["name"], "", intro, ""]
    for heading, points in sections:
        lines.append(heading)
        lines += [f"• {p}" for p in points]
        lines.append("")
    lines += [f"{LINK_LABEL} {tool['link']}", "", cta, "", tag_line]
    caption = "\n".join(lines).strip()
    if len(caption) > MAX_CAPTION:
        raise ValueError(f"caption too long ({len(caption)})")
    return {
        "tool": tool["name"], "link": tool["link"], "hook": hook, "title": hook, "teaser": teaser,
        "caption": caption, "hashtags": tags, "alt": f"{tool['name']}: {hook}. {teaser}"[:1000],
    }


def _previous_block(history, name, rejected):
    parts = []
    old = [h for h in history if h.get("tool") == name and h.get("status") == "approved" and h.get("caption_head")][-2:]
    if old:
        parts.append("PREVIOUS POSTS ABOUT THIS TOOL (write something clearly different: new hook, new intro, new wording, different order of blocks):")
        for h in old:
            parts.append(f"- hook: {h.get('hook', '')}\n  start of caption: {h['caption_head'][:300]!r}")
    if rejected:
        parts.append("VERSIONS THE EDITOR REJECTED JUST NOW (do not reuse their hooks or wording):")
        for p in rejected[-3:]:
            parts.append(f"- hook: {p['hook']}\n  start of caption: {p['caption'][:250]!r}")
    return ("\n" + "\n".join(parts) + "\n") if parts else ""


def generate(tool, history, pass_no=1, variation=0, rejected=()):
    angle = ANGLES[(pass_no - 1 + variation) % len(ANGLES)]
    prompt = (PROMPT.replace("<<LANGUAGE>>", LANGUAGE).replace("<<NAME>>", tool["name"])
              .replace("<<LINK>>", tool["link"]).replace("<<DESCRIPTION>>", tool["description"])
              .replace("<<ANGLE>>", angle).replace("<<PREVIOUS>>", _previous_block(history, tool["name"], rejected)))
    last = None
    for attempt in range(3):
        try:
            return _build(tool, _parse(_ask(prompt)))
        except (ValueError, KeyError, TypeError, json.JSONDecodeError) as e:
            last = e
            print(f"[writer] answer rejected (attempt {attempt + 1}): {e}")
            time.sleep(3)
    raise RuntimeError(f"The model's answer could not be used after 3 tries ({last})")
