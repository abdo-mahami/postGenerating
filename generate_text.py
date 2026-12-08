"""Generate a post that is grounded in the tool's official website.

Pipeline: pick tool (curated list) -> fetch its official page -> ask Gemini to use ONLY that text,
and to give a verbatim quote as evidence for every tip -> the script checks each quote really
appears in the page and drops any tip that is not backed up."""
import json
import os
import random
import re
import time
from urllib.parse import urlparse

import requests

import sources

# name -> official website (this is also the link shown in the post). Edit freely.
TOOLS = {
    "ChatGPT": "https://chatgpt.com/",
    "Claude": "https://claude.ai/",
    "Google Gemini": "https://gemini.google.com/",
    "Perplexity": "https://www.perplexity.ai/",
    "NotebookLM": "https://notebooklm.google/",
    "Notion AI": "https://www.notion.com/product/ai",
    "Grammarly": "https://www.grammarly.com/",
    "QuillBot": "https://quillbot.com/",
    "Otter.ai": "https://otter.ai/",
    "Gamma": "https://gamma.app/",
    "Canva": "https://www.canva.com/",
    "Elicit": "https://elicit.com/",
    "Consensus": "https://consensus.app/",
    "Scholarcy": "https://www.scholarcy.com/",
    "Wolfram Alpha": "https://www.wolframalpha.com/",
    "Photomath": "https://photomath.com/",
    "Quizlet": "https://quizlet.com/",
    "Microsoft Copilot": "https://copilot.microsoft.com/",
    "DeepL": "https://www.deepl.com/translator",
    "ChatPDF": "https://www.chatpdf.com/",
    "Semantic Scholar": "https://www.semanticscholar.org/",
    "ResearchRabbit": "https://www.researchrabbit.ai/",
    "Connected Papers": "https://www.connectedpapers.com/",
    "Speechify": "https://speechify.com/",
    "Napkin AI": "https://www.napkin.ai/",
    "Mapify": "https://mapify.so/",
    "Humata": "https://www.humata.ai/",
    "Descript": "https://www.descript.com/",
    "Khanmigo": "https://www.khanmigo.ai/",
}

ANGLES = [
    "summarizing lectures and documents",
    "writing and improving essays and reports",
    "finding and understanding academic research",
    "preparing for exams",
    "making presentations quickly",
    "organizing notes and study time",
    "learning languages and translating",
    "solving math and science problems",
]

MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite")
FALLBACKS = [m.strip() for m in os.environ.get("GEMINI_FALLBACK_MODELS", "").split(",") if m.strip()]
MAX_TOOLS_TRIED = 8       # if a tool's site can't be fetched / verified, try another tool
MAX_GEMINI_CALLS = 10     # safety cap per post
ATTEMPTS_PER_TOOL = 2

PROMPT = """You write short social media posts (Pinterest / Instagram) for Arabic-speaking college students about AI tools.
You are given SOURCE text copied from the tool's official website. Use ONLY information that is in SOURCE.

Tool: <<TOOL>>
Official site: <<URL>>
Preferred focus (only if SOURCE supports it): <<ANGLE>>

HARD RULES
- Every capability you mention must be backed by an "evidence" quote: a SHORT phrase of 6 to 15 words copied EXACTLY, word for word, from SOURCE (same language as SOURCE, no edits, no translation, no ellipsis). Short quotes are safer: copy one clean phrase, do not merge two places.
- Do NOT mention prices, plans, free limits, numbers, statistics, ratings, user counts, awards, or comparisons with other tools. Do NOT invent features.
- If SOURCE does not clearly describe at least 3 student-relevant capabilities, return exactly {"error": "insufficient source"}.
- Arabic text: simple, friendly Modern Standard Arabic. Keep the tool name in English. No emoji in headline, bullet, tip, intro.

SOURCE:
\"\"\"
<<SOURCE>>
\"\"\"

Return ONLY a JSON object:
{
  "headline": Arabic hook, max 50 characters,
  "title": Arabic post title, max 90 characters,
  "intro": Arabic, ONE sentence, max 100 characters: what the tool is (based on SOURCE),
  "items": [ exactly 5 objects, each: {"bullet": Arabic, max 55 characters, "tip": Arabic, max 85 characters, a concrete way a student can use ONE capability, "evidence": verbatim quote from SOURCE} ],
  "cta": Arabic call to save the post, max 45 characters,
  "hashtags": [5 or 6 strings without the # sign, mixing Arabic and English]
}
"""


def pick_tool(history, exclude=()):
    approved = [h["tool"] for h in history if h.get("status") == "approved"]
    recent = approved[-max(1, len(TOOLS) - 6):]
    names = list(TOOLS)
    candidates = [t for t in names if t not in recent and t not in exclude]
    candidates = candidates or [t for t in names if t not in exclude] or names
    return random.choice(candidates)


def _call_gemini(model, prompt):
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    headers = {"x-goog-api-key": os.environ["GEMINI_API_KEY"], "Content-Type": "application/json"}
    body = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.4, "responseMimeType": "application/json"},
    }
    r = requests.post(url, headers=headers, json=body, timeout=120)
    if r.status_code != 200:
        raise RuntimeError(f"Gemini HTTP {r.status_code}: {r.text[:300]}")
    return r.json()["candidates"][0]["content"]["parts"][0]["text"]


def _ask_gemini(prompt):
    last = None
    for model in [MODEL] + FALLBACKS:
        for attempt in range(3):
            try:
                return _call_gemini(model, prompt)
            except Exception as e:  # noqa: BLE001
                last = e
                print(f"[text] {model} attempt {attempt + 1} failed: {e}")
                time.sleep(5 * (attempt + 1))
    raise RuntimeError(f"Gemini failed: {last}")


def _parse(text):
    text = re.sub(r"^```(?:json)?|```$", "", text.strip(), flags=re.M).strip()
    return json.loads(text)


class InsufficientSource(Exception):
    pass


def _build_post(tool, url, raw, source):
    if isinstance(raw, dict) and raw.get("error"):
        raise InsufficientSource(raw["error"])
    src_norm = sources.norm(source)

    verified = []
    for it in raw.get("items", []):
        ev = str(it.get("evidence", "")).strip()
        if sources.supports(ev, source) and str(it.get("tip", "")).strip() and str(it.get("bullet", "")).strip():
            verified.append({"bullet": it["bullet"].strip(), "tip": it["tip"].strip(), "evidence": ev})
        else:
            print(f"[verify] dropped unsupported tip: {str(it.get('tip'))[:60]!r}")
    if len(verified) < 3:
        raise ValueError(f"only {len(verified)} tips backed by the source")
    verified = verified[:3]

    intro, cta = str(raw["intro"]).strip(), str(raw.get("cta", "")).strip()
    tips = "\n".join(f"✅ {v['tip']}" for v in verified)
    description = f"{intro}\n\n{tips}\n\n{cta}\n\n🔗 {url}" if cta else f"{intro}\n\n{tips}\n\n🔗 {url}"
    if len(description) > 500:  # Pinterest descriptions are limited to about 500 characters
        description = f"{intro}\n\n{tips}\n\n🔗 {url}"
    if len(description) > 500:
        raise ValueError("description too long")

    tags = [str(t).strip().lstrip("#").replace(" ", "_") for t in raw.get("hashtags", []) if str(t).strip()]
    post = {
        "tool": tool,
        "link": url,
        "headline": str(raw["headline"]).strip(),
        "title": str(raw["title"]).strip()[:100],
        "bullets": [v["bullet"] for v in verified],
        "description": description,
        "hashtags": tags[:6],
        "evidence": [v["evidence"] for v in verified],
    }
    if not post["headline"] or not post["title"]:
        raise ValueError("empty headline/title")
    return post


def generate_post(history, exclude=()):
    tried = set(exclude)
    failures, gemini_calls = [], 0
    for _ in range(MAX_TOOLS_TRIED):
        if gemini_calls >= MAX_GEMINI_CALLS:
            break
        tool = pick_tool(history, tried)
        tried.add(tool)
        url = TOOLS[tool]
        try:
            source = sources.fetch_source(url, tool)
        except sources.SourceError as e:
            print(f"[text] skipping {tool}: could not read its official site ({e})")
            failures.append(f"{tool}: site unreadable ({str(e)[:90]})")
            continue

        prompt = (PROMPT.replace("<<TOOL>>", tool).replace("<<URL>>", url)
                  .replace("<<ANGLE>>", random.choice(ANGLES)).replace("<<SOURCE>>", source))
        for attempt in range(ATTEMPTS_PER_TOOL):
            gemini_calls += 1
            try:
                return _build_post(tool, url, _parse(_ask_gemini(prompt)), source)
            except InsufficientSource:
                print(f"[text] {tool}: source not informative enough, trying another tool")
                failures.append(f"{tool}: page not informative enough")
                break
            except (ValueError, KeyError, TypeError, json.JSONDecodeError) as e:
                print(f"[text] {tool} attempt {attempt + 1} rejected: {e}")
                if attempt == ATTEMPTS_PER_TOOL - 1:
                    failures.append(f"{tool}: {str(e)[:60]}")
                time.sleep(4)
    summary = " | ".join(failures)[:1200]
    raise RuntimeError(f"Could not produce a verified post. Tried: {summary}")
