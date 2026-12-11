"""Instagram image (1080x1350, 4:5): logo card + hook + teaser + 'details in the caption' pill.
Two layouts and eight color themes, so repeated posts about the same tool look different."""
import glob
import hashlib
import os

from PIL import Image, ImageDraw, ImageFilter, ImageFont, features

W, H = 1080, 1350

try:
    import arabic_reshaper
    try:
        from bidi import get_display
    except ImportError:
        from bidi.algorithm import get_display
    HAVE_RESHAPER = True
except ImportError:
    HAVE_RESHAPER = False

RAQM = features.check("raqm") and features.check("fribidi")
# raqm: Pillow shapes + reorders Arabic itself (preferred).
# reshaper: we shape + reorder, and Pillow must use the BASIC layout engine (otherwise text is reversed twice).
MODE = "raqm" if RAQM else ("reshaper" if HAVE_RESHAPER else "plain")

THEMES = [
    dict(c1=(24, 16, 64), c2=(88, 42, 170), accent=(255, 196, 61)),
    dict(c1=(6, 40, 61), c2=(14, 116, 144), accent=(250, 204, 21)),
    dict(c1=(60, 10, 40), c2=(190, 45, 100), accent=(255, 214, 102)),
    dict(c1=(10, 50, 40), c2=(16, 130, 100), accent=(255, 226, 120)),
    dict(c1=(20, 30, 70), c2=(40, 90, 200), accent=(120, 230, 200)),
    dict(c1=(45, 20, 10), c2=(180, 80, 30), accent=(255, 222, 120)),
    dict(c1=(15, 25, 45), c2=(70, 70, 160), accent=(160, 220, 255)),
    dict(c1=(30, 10, 50), c2=(120, 40, 140), accent=(255, 170, 200)),
]
WHITE = (255, 255, 255)
DARK = (25, 20, 50)

# Two layouts (A = logo on top, B = hook on top). y values are line centers unless noted.
LAYOUTS = [
    dict(card=440, card_top=180, name_y=700, bar=(758, 766), hook_y=858, hook_size=72, teaser_gap=58),
    dict(card=400, card_top=480, name_y=935, bar=(992, 1000), hook_y=262, hook_size=76, teaser_gap=None, teaser_y=1062),
]
PILL = (1195, 1272)


def _first(patterns):
    for p in patterns:
        hits = sorted(glob.glob(p, recursive=True))
        if hits:
            return hits[0]
    return None


def arabic_font_path():
    return _first([
        "fonts/*Bold*.ttf", "fonts/*.ttf",          # your own font wins (Cairo / Tajawal Bold recommended)
        "/usr/share/fonts/**/DejaVuSans-Bold.ttf",   # has Arabic + Latin
        "/usr/share/fonts/**/Amiri-Bold.ttf",        # has Arabic + Latin
    ])


def latin_font_path():
    return _first([
        "/usr/share/fonts/**/NotoSans-Bold.ttf",
        "/usr/share/fonts/**/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/**/LiberationSans-Bold.ttf",
    ]) or arabic_font_path()


def load_font(path, size):
    engine = ImageFont.Layout.RAQM if MODE == "raqm" else ImageFont.Layout.BASIC
    f = ImageFont.truetype(path, size, layout_engine=engine)
    try:
        f.set_variation_by_name("Bold")
    except Exception:  # noqa: BLE001  (static fonts have no variations)
        pass
    return f


# ---------- Arabic text helpers ----------
def _prep(text):
    if MODE == "reshaper":
        return get_display(arabic_reshaper.reshape(text))
    return text


def _kw():
    return {"direction": "rtl", "language": "ar"} if MODE == "raqm" else {}


def tw(draw, text, font):
    return draw.textlength(_prep(text), font=font, **_kw())


def dtext(draw, xy, text, font, fill, anchor):
    draw.text(xy, _prep(text), font=font, fill=fill, anchor=anchor, **_kw())


def wrap(draw, text, font, max_w):
    lines, cur = [], ""
    for word in text.split():
        trial = f"{cur} {word}".strip()
        if tw(draw, trial, font) <= max_w or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines


def fit_wrapped(draw, text, path, start, minimum, max_w, max_lines):
    size = start
    while True:
        font = load_font(path, size)
        lines = wrap(draw, text, font, max_w)
        if len(lines) <= max_lines or size <= minimum:
            return font, lines
        size -= 4


# ---------- drawing ----------
def _background(theme):
    mask = Image.linear_gradient("L").resize((W, H))
    img = Image.composite(Image.new("RGB", (W, H), theme["c2"]), Image.new("RGB", (W, H), theme["c1"]), mask).convert("RGBA")
    deco = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(deco)
    a = theme["accent"]
    d.ellipse((-220, -220, 380, 380), fill=(*a, 38))
    d.ellipse((W - 300, H - 450, W + 300, H + 150), fill=(255, 255, 255, 22))
    d.ellipse((W - 220, 120, W + 80, 420), fill=(255, 255, 255, 16))
    return Image.alpha_composite(img, deco)


def _is_light(logo):
    px = [p for p in logo.resize((64, 64)).getdata() if p[3] > 128]
    if not px:
        return False
    return sum(0.299 * r + 0.587 * g + 0.114 * b for r, g, b, _ in px) / len(px) > 225


def _shadow(box, radius):
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    x0, y0, x1, y1 = box
    ImageDraw.Draw(layer).rounded_rectangle((x0, y0 + 16, x1, y1 + 16), radius=radius, fill=(0, 0, 0, 110))
    return layer.filter(ImageFilter.GaussianBlur(22))


def build_image(post, out_path="out/post.jpg", logo_path=None, pass_no=1, variation=0):
    """Saves a JPEG (Instagram) and a lossless PNG (the file you download). Returns out_path."""
    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    ar_path, lat_path = arabic_font_path(), latin_font_path()
    if not ar_path:
        raise RuntimeError("No Arabic-capable font found. Put a .ttf file in the fonts/ folder.")

    theme_idx = (int(hashlib.md5(post["tool"].encode()).hexdigest(), 16) + (pass_no - 1) * 3 + variation * 2) % len(THEMES)
    theme = THEMES[theme_idx]
    accent = theme["accent"]
    L = LAYOUTS[(pass_no - 1 + variation) % len(LAYOUTS)]
    print(f"[image] mode={MODE} theme={theme_idx} layout={'AB'[(pass_no - 1 + variation) % 2]} logo={'yes' if logo_path else 'MISSING'}")

    img = _background(theme)
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)

    # badge
    badge = "أدوات الذكاء الاصطناعي للطلاب"
    f_badge = load_font(ar_path, 34)
    bw = tw(d, badge, f_badge) + 90
    d.rounded_rectangle((W / 2 - bw / 2, 62, W / 2 + bw / 2, 136), radius=37, fill=(*accent, 255))
    dtext(d, (W / 2, 99), badge, f_badge, DARK, "mm")

    # logo card
    size, top = L["card"], L["card_top"]
    box = (W / 2 - size / 2, top, W / 2 + size / 2, top + size)
    logo = None
    if logo_path:
        try:
            logo = Image.open(logo_path).convert("RGBA")
            logo.thumbnail((int(size * 0.76), int(size * 0.76)), Image.LANCZOS)
        except Exception:  # noqa: BLE001
            logo = None
    card_fill = (28, 28, 40, 255) if (logo and _is_light(logo)) else (255, 255, 255, 255)
    img = Image.alpha_composite(img, _shadow(box, 76))
    d.rounded_rectangle(box, radius=76, fill=card_fill)
    if logo:
        layer.paste(logo, (int(W / 2 - logo.width / 2), int(top + size / 2 - logo.height / 2)), logo)
    else:  # fallback badge: first letter
        r = int(size * 0.32)
        d.ellipse((W / 2 - r, top + size / 2 - r, W / 2 + r, top + size / 2 + r), fill=(*accent, 255))
        d.text((W / 2, top + size / 2), post["tool"][0].upper(), font=load_font(lat_path, int(size * 0.5)), fill=DARK, anchor="mm")

    # tool name (Latin) + accent bar
    s = 84
    while True:
        f_name = load_font(lat_path, s)
        if d.textlength(post["tool"], font=f_name) <= 900 or s <= 40:
            break
        s -= 4
    d.text((W / 2, L["name_y"]), post["tool"], font=f_name, fill=WHITE, anchor="mm")
    b1, b2 = L["bar"]
    d.rounded_rectangle((W / 2 - 70, b1, W / 2 + 70, b2), radius=4, fill=(*accent, 255))

    # hook
    f_hook, hook_lines = fit_wrapped(d, post["hook"], ar_path, L["hook_size"], 40, 920, 2)
    lh = int(f_hook.size * 1.38)
    y = L["hook_y"]
    for line in hook_lines:
        dtext(d, (W / 2, y), line, f_hook, WHITE, "mm")
        y += lh
    hook_end = y - lh

    # teaser
    f_tz, tz_lines = fit_wrapped(d, post["teaser"], ar_path, 40, 30, 880, 2)
    ty = L.get("teaser_y") or (hook_end + lh / 2 + L["teaser_gap"])
    for line in tz_lines:
        dtext(d, (W / 2, ty), line, f_tz, (255, 255, 255, 215), "mm")
        ty += int(f_tz.size * 1.35)

    # footer pill: "full details in the caption" + small down arrow
    pill_text = "التفاصيل كاملة في الكابشن"
    f_pill = load_font(ar_path, 38)
    pw = tw(d, pill_text, f_pill) + 150
    p1, p2 = PILL
    d.rounded_rectangle((W / 2 - pw / 2, p1, W / 2 + pw / 2, p2), radius=39, fill=(*accent, 255))
    cy = (p1 + p2) / 2
    dtext(d, (W / 2 + 28, cy), pill_text, f_pill, DARK, "mm")
    ax = W / 2 - pw / 2 + 62
    d.polygon([(ax - 17, cy - 9), (ax + 17, cy - 9), (ax, cy + 13)], fill=DARK)

    final = Image.alpha_composite(img, layer).convert("RGB")
    final.save(out_path, quality=92)
    final.save(os.path.splitext(out_path)[0] + ".png", optimize=True)
    return out_path
