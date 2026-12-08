"""Generate the post text (Arabic) with the Gemini free tier."""
import json
import os
import random
import re
import time

import requests

# Well-known tools only. Add or remove freely.
TOOLS = [
    "ChatGPT", "Claude", "Google Gemini", "Perplexity", "NotebookLM",
    "Notion AI", "Grammarly", "QuillBot", "Otter.ai", "Gamma",
    "Canva", "Elicit", "Consensus", "Scholarcy", "Wolfram Alpha",
    "Photomath", "Quizlet", "Microsoft Copilot", "DeepL", "ChatPDF",
    "Semantic Scholar", "ResearchRabbit", "Connected Papers", "Speechify",
    "Napkin AI", "Mapify", "Humata", "Descript", "Khanmigo", "Zotero",
]

ANGLES = [
    "summarizing long lectures and PDFs",
    "writing and improving essays and reports",
    "finding and understanding academic research",
    "preparing for exams and making flashcards",
    "making presentations quickly",
    "organizing notes and study schedules",
    "learning languages and translating",
    "solving math and science problems step by step",
]

MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite")
FALLBACKS = [m.strip() for m in os.environ.get("GEMINI_FALLBACK_MODELS", "").split(",") if m.strip()]

PROMPT = """You write short social media posts (Pinterest / Instagram) for Arabic-speaking college students about AI tools.

Tool: {tool}
Angle: {angle}

Rules:
- Write in simple, friendly Modern Standard Arabic. Motivating, practical, not salesy. Keep the tool name in English.
- Do NOT invent facts, prices, free-plan limits, statistics or features you are not sure about. Stick to well-known, general capabilities. Never mention prices.
- Give concrete student use cases.

Return ONLY a JSON object with exactly these keys:
- "tool": the tool name
- "headline": Arabic hook, max 50 characters, no emoji
- "bullets": array of exactly 3 Arabic strings, each max 55 characters, no emoji
- "title": Arabic post title, max 90 characters
- "description": Arabic, 150 to 240 characters (STRICT maximum 250), may include 1-2 emojis, ends with a short call to save the post
- "hashtags": array of 5 or 6 strings without the # sign, mixing Arabic and English
"""


def pick_tool(history, exclude=()):
    approved = [h["tool"] for h in history if h.get("status") == "approved"]
    recent = approved[-max(1, len(TOOLS) - 6):]
    candidates = [t for t in TOOLS if t not in recent and t not in exclude]
    candidates = candidates or [t for t in TOOLS if t not in exclude] or TOOLS
    return random.choice(candidates)


def _call_gemini(model, prompt):
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    headers = {"x-goog-api-key": os.environ["GEMINI_API_KEY"], "Content-Type": "application/json"}
    body = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.9, "responseMimeType": "application/json"},
    }
    r = requests.post(url, headers=headers, json=body, timeout=90)
    if r.status_code != 200:
        raise RuntimeError(f"Gemini HTTP {r.status_code}: {r.text[:300]}")
    data = r.json()
    return data["candidates"][0]["content"]["parts"][0]["text"]


def _parse(text):
    text = text.strip()
    text = re.sub(r"^```(?:json)?|```$", "", text, flags=re.M).strip()
    return json.loads(text)


def _validate(post, tool):
    bullets = [str(b).strip() for b in post.get("bullets", []) if str(b).strip()]
    if len(bullets) < 3:
        raise ValueError("need 3 bullets")
    tags = [str(t).strip().lstrip("#").replace(" ", "_") for t in post.get("hashtags", []) if str(t).strip()]
    clean = {
        "tool": tool,
        "headline": str(post["headline"]).strip(),
        "bullets": bullets[:3],
        "title": str(post["title"]).strip()[:100],
        "description": str(post["description"]).strip(),
        "hashtags": tags[:6],
    }
    if not all([clean["headline"], clean["title"], clean["description"]]):
        raise ValueError("empty field")
    if len(clean["description"]) > 256:  # Telegram copy buttons hold at most 256 characters
        raise ValueError("description too long")
    return clean


def generate_post(history, exclude=()):
    tool = pick_tool(history, exclude)
    angle = random.choice(ANGLES)
    prompt = PROMPT.format(tool=tool, angle=angle)
    last_err = None
    for model in [MODEL] + FALLBACKS:
        for attempt in range(3):
            try:
                return _validate(_parse(_call_gemini(model, prompt)), tool)
            except Exception as e:  # noqa: BLE001
                last_err = e
                print(f"[text] {model} attempt {attempt + 1} failed: {e}")
                time.sleep(5 * (attempt + 1))
    raise RuntimeError(f"Text generation failed: {last_err}")
