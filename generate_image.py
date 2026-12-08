"""Build a 1000x1500 Pinterest-style image with Pillow (Arabic-safe, no AI needed)."""
import glob
import hashlib
import os

from PIL import Image, ImageDraw, ImageFont, features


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
# reshaper: we shape + reorder, and Pillow must use the BASIC layout engine (otherwise text gets reversed twice).
MODE = "raqm" if RAQM else ("reshaper" if HAVE_RESHAPER else "plain")

THEMES = [
    dict(c1=(24, 16, 64), c2=(88, 42, 170), accent=(255, 196, 61)),
    dict(c1=(6, 40, 61), c2=(14, 116, 144), accent=(250, 204, 21)),
    dict(c1=(60, 10, 40), c2=(190, 45, 100), accent=(255, 214, 102)),
    dict(c1=(10, 50, 40), c2=(16, 130, 100), accent=(255, 226, 120)),
    dict(c1=(20, 30, 70), c2=(40, 90, 200), accent=(120, 230, 200)),
]
WHITE = (255, 255, 255)
DARK = (25, 20, 50)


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
# Two layouts: "pin" = 2:3 (Pinterest), "ig" = 4:5 (Instagram feed accepts 4:5 to 1.91:1)
LAYOUTS = {
    "pin": dict(W=1000, H=1500, badge_y=(75, 150), tool_y=270, tool_size=140, tool_w=840, bar_y=(355, 365),
                head_y=440, head_size=70, head_w=840, card_x=(80, 920), card_h=180, gap=26, y0=770,
                bullet_w=660, foot_y=1420, handle_y=1465),
    "ig": dict(W=1080, H=1350, badge_y=(62, 136), tool_y=225, tool_size=130, tool_w=920, bar_y=(300, 310),
               head_y=395, head_size=64, head_w=920, card_x=(70, 1010), card_h=190, gap=24, y0=600,
               bullet_w=790, foot_y=1275, handle_y=1320),
}


def _background(theme, W, H):
    mask = Image.linear_gradient("L").resize((W, H))
    img = Image.composite(Image.new("RGB", (W, H), theme["c2"]), Image.new("RGB", (W, H), theme["c1"]), mask)
    img = img.convert("RGBA")
    deco = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(deco)
    a = theme["accent"]
    d.ellipse((-220, -220, 380, 380), fill=(*a, 38))
    d.ellipse((W - 300, H - 450, W + 300, H + 150), fill=(255, 255, 255, 22))
    d.ellipse((W - 220, 120, W + 80, 420), fill=(255, 255, 255, 16))
    return Image.alpha_composite(img, deco)


def build_image(post, out_path="out/post.jpg", fmt="pin"):
    """fmt 'pin': 1000x1500 JPEG + lossless PNG.  fmt 'ig': 1080x1350 JPEG (sRGB, what Instagram needs)."""
    L = LAYOUTS[fmt]
    W, H = L["W"], L["H"]
    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    ar_path, lat_path = arabic_font_path(), latin_font_path()
    if not ar_path:
        raise RuntimeError("No Arabic-capable font found. Put a .ttf file in the fonts/ folder.")
    print(f"[image] fmt={fmt} {W}x{H} mode={MODE} arabic_font={ar_path} latin_font={lat_path}")

    idx = int(hashlib.md5(post["tool"].encode()).hexdigest(), 16) % len(THEMES)
    theme = THEMES[idx]
    accent = theme["accent"]
    img = _background(theme, W, H)
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)

    # badge
    badge = "أدوات الذكاء الاصطناعي للطلاب"
    f_badge = load_font(ar_path, 34)
    bw = tw(d, badge, f_badge) + 90
    y1, y2 = L["badge_y"]
    d.rounded_rectangle((W / 2 - bw / 2, y1, W / 2 + bw / 2, y2), radius=38, fill=(*accent, 255))
    dtext(d, (W / 2, (y1 + y2) / 2), badge, f_badge, DARK, "mm")

    # tool name (Latin)
    size = L["tool_size"]
    while True:
        f_tool = load_font(lat_path, size)
        if d.textlength(post["tool"], font=f_tool) <= L["tool_w"] or size <= 50:
            break
        size -= 6
    d.text((W / 2, L["tool_y"]), post["tool"], font=f_tool, fill=WHITE, anchor="mm")
    b1, b2 = L["bar_y"]
    d.rounded_rectangle((W / 2 - 70, b1, W / 2 + 70, b2), radius=5, fill=(*accent, 255))

    # headline
    f_head, head_lines = fit_wrapped(d, post["headline"], ar_path, L["head_size"], 46, L["head_w"], 3)
    lh = int(f_head.size * 1.4)
    y = L["head_y"] + (3 - len(head_lines)) * lh // 2
    for line in head_lines:
        dtext(d, (W / 2, y), line, f_head, WHITE, "mm")
        y += lh

    # bullet cards
    x0, x1 = L["card_x"]
    card_h, gap, y0 = L["card_h"], L["gap"], L["y0"]
    f_num = load_font(lat_path, 40)
    for i, text in enumerate(post["bullets"][:3]):
        top = y0 + i * (card_h + gap)
        d.rounded_rectangle((x0, top, x1, top + card_h), radius=36, fill=(255, 255, 255, 38))
        cy = top + card_h / 2
        d.ellipse((x1 - 94, cy - 34, x1 - 26, cy + 34), fill=(*accent, 255))
        d.text((x1 - 60, cy), str(i + 1), font=f_num, fill=DARK, anchor="mm")
        f_b, lines = fit_wrapped(d, text, ar_path, 44, 30, L["bullet_w"], 2)
        step = int(f_b.size * 1.35)
        yy = cy - (len(lines) - 1) * step / 2
        for line in lines:
            dtext(d, (x1 - 120, yy), line, f_b, WHITE, "rm")
            yy += step

    # footer
    f_foot = load_font(ar_path, 34)
    dtext(d, (W / 2, L["foot_y"]), "احفظ المنشور وشاركه مع زميلك", f_foot, (*WHITE[:3], 220), "mm")
    handle = os.environ.get("BRAND_HANDLE", "").strip()
    if handle:
        d.text((W / 2, L["handle_y"]), handle, font=load_font(lat_path, 28), fill=(*accent, 255), anchor="mm")

    final = Image.alpha_composite(img, layer).convert("RGB")
    final.save(out_path, quality=92)
    if fmt == "pin":  # lossless PNG: the file you download
        final.save(os.path.splitext(out_path)[0] + ".png", optimize=True)
    return out_path
