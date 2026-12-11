"""tools.csv is the single source of truth. This module reads it and finds the logos."""
import csv
import io
import os

SHEET_PATH = os.environ.get("SHEET_PATH") or "tools.csv"
LOGO_DIR = "logos"
MIN_DESCRIPTION = 250  # characters; shorter descriptions give thin posts


class SheetError(Exception):
    pass


def load_tools(path=SHEET_PATH):
    if not os.path.exists(path):
        raise SheetError(f"{path} was not found in the repo")
    with open(path, encoding="utf-8-sig", newline="") as f:
        text = f.read()
    if not text.strip():
        raise SheetError(f"{path} is empty")
    head = text.splitlines()[0]
    delimiter = max((",", ";", "\t"), key=head.count)  # Excel in some countries saves with ';'
    reader = csv.DictReader(io.StringIO(text, newline=""), delimiter=delimiter)
    cols = {(c or "").strip().lower(): c for c in (reader.fieldnames or [])}
    missing = [c for c in ("name", "link", "description") if c not in cols]
    if missing:
        raise SheetError(f"{path} is missing column(s): {', '.join(missing)} (found: {', '.join(cols) or 'none'})")

    tools, seen = [], set()
    for row in reader:
        name = (row.get(cols["name"]) or "").strip()
        if not name:
            continue
        if name.lower() in seen:
            raise SheetError(f"duplicate tool name in {path}: {name}")
        seen.add(name.lower())
        tools.append({
            "name": name,
            "link": (row.get(cols["link"]) or "").strip(),
            "description": (row.get(cols["description"]) or "").strip(),
        })
    if not tools:
        raise SheetError(f"{path} contains no tools")
    return tools


def logo_path(name):
    """logos/<name with spaces replaced by _>.png  (e.g. 'Google Gemini' -> logos/Google_Gemini.png)."""
    wanted = name.replace(" ", "_") + ".png"
    exact = os.path.join(LOGO_DIR, wanted)
    if os.path.exists(exact):
        return exact
    if os.path.isdir(LOGO_DIR):  # tolerate upper/lower case differences
        for f in os.listdir(LOGO_DIR):
            if f.lower() == wanted.lower():
                return os.path.join(LOGO_DIR, f)
    return None


def check_report(tools):
    """Returns (problems, warnings) as lists of text lines."""
    problems, warnings = [], []
    for t in tools:
        n = t["name"]
        lp = logo_path(n)
        if not lp:
            problems.append(f"{n}: logo missing -> expected logos/{n.replace(' ', '_')}.png")
        else:
            try:
                from PIL import Image
                size = Image.open(lp).size
                if size != (1000, 1000):
                    warnings.append(f"{n}: logo is {size[0]}x{size[1]}, expected 1000x1000")
            except Exception:  # noqa: BLE001
                problems.append(f"{n}: logo file cannot be opened ({lp})")
        if not t["link"].lower().startswith(("http://", "https://")):
            problems.append(f"{n}: link must start with http:// or https:// (found '{t['link'][:40]}')")
        if len(t["description"]) < MIN_DESCRIPTION:
            warnings.append(f"{n}: description is short ({len(t['description'])} characters, aim for {MIN_DESCRIPTION}+)")
    return problems, warnings
