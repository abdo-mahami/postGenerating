"""Which tool is next? One 'pass' = every tool in the sheet posted once.
Pass 1 follows the sheet order, later passes use a shuffled order. When the sheet's tool list changes,
rotation restarts; when it does not change (you did not update it), passes simply keep repeating."""
import json
import random

PATH = "rotation.json"


def load(path=PATH):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def save(state, path=PATH):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=1)


def _fresh(names, month):
    return {"roster": list(names), "order": list(names), "done": [], "skipped": [], "pass": 1,
            "first_seen": month, "reminded": ""}


def sync(state, names, month):
    """Compare the sheet with the saved state. Returns a list of notices for Telegram."""
    notices = []
    old = state.get("roster") or []
    if not old:
        state.clear()
        state.update(_fresh(names, month))
        notices.append(f"📋 Sheet loaded: {len(names)} tools. Starting pass 1.")
    elif set(names) != set(old):
        if set(names) > set(old):  # only additions: keep the progress
            added = [n for n in names if n not in old]
            state["roster"] = list(names)
            state["order"] = state["order"] + added
            notices.append(f"➕ {len(added)} new tool(s) added to the current pass: {', '.join(added)}")
        else:  # tools removed or replaced: this is a new sheet
            state.clear()
            state.update(_fresh(names, month))
            notices.append(f"🆕 New sheet detected ({len(names)} tools). Starting again from pass 1.")
    elif month != state.get("first_seen") and state.get("reminded") != month:
        state["reminded"] = month
        notices.append(f"📅 New month, but tools.csv was not updated. Repeating the same sheet (pass {state['pass']}).")
    return notices


def _pending(state, exclude=()):
    gone = set(state["done"]) | set(state["skipped"]) | set(exclude)
    return [n for n in state["order"] if n not in gone]


def _new_pass(state):
    last = state["done"][-1] if state["done"] else None
    state["pass"] += 1
    order = list(state["roster"])
    random.Random(f"{state.get('first_seen')}-{state['pass']}").shuffle(order)
    if len(order) > 1 and order[0] == last:  # never the same tool twice in a row across passes
        order[0], order[1] = order[1], order[0]
    state["order"], state["done"], state["skipped"] = order, [], []


def next_tool(state, allow_new_pass=True):
    if not _pending(state) and allow_new_pass:
        _new_pass(state)
    pending = _pending(state)
    return pending[0] if pending else None


def position(state):
    return len(state["done"]) + len(state["skipped"]) + 1, len(state["order"])


def mark_done(state, name):
    if name not in state["done"]:
        state["done"].append(name)


def mark_skipped(state, name):
    if name not in state["skipped"]:
        state["skipped"].append(name)
