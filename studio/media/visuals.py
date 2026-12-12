"""Visuals Agent (deterministic): edit plan ke overlays ko transparent PNG cards me render karta hai.
Types: keyword, bullets, diagram (flow boxes + arrows), code (editor style), cta. Thumbnail bhi."""
import os, re
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageFilter

INK = (22, 33, 62, 236)
INK_SOLID = (22, 33, 62, 255)
MARKER = (255, 210, 63, 255)
WHITE = (255, 255, 255, 255)
TEAL = (38, 166, 154, 255)
CODE_BG = (16, 20, 30, 242)

FONT_CANDIDATES = {
    "bold": ["C:/Windows/Fonts/seguibl.ttf", "C:/Windows/Fonts/arialbd.ttf",
             "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"],
    "regular": ["C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/arial.ttf",
                "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"],
    "mono": ["C:/Windows/Fonts/consola.ttf", "C:/Windows/Fonts/cour.ttf",
             "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"],
}


def font(kind, size):
    for p in FONT_CANDIDATES[kind]:
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default(size=size)


def wrap(draw, text, fnt, max_w):
    words, lines, cur = str(text).split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if draw.textlength(t, font=fnt) <= max_w or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def _panel(w, h, fill=INK, radius=34, accent=True):
    pad = 30  # shadow ke liye jagah
    im = Image.new("RGBA", (w + pad * 2, h + pad * 2), (0, 0, 0, 0))
    sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([pad, pad + 10, pad + w, pad + h + 10], radius, fill=(0, 0, 0, 120))
    im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(14)))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([pad, pad, pad + w, pad + h], radius, fill=fill)
    if accent:
        d.rounded_rectangle([pad, pad, pad + 14, pad + h], 7, fill=MARKER)
    return im, d, pad


def card_keyword(title, subtitle="", W=940):
    tmp = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    ft, fs = font("bold", 76), font("regular", 44)
    tl = wrap(tmp, title, ft, W - 120)[:3]
    sl = wrap(tmp, subtitle, fs, W - 120)[:2] if subtitle else []
    h = 70 + len(tl) * 92 + (20 + len(sl) * 56 if sl else 0) + 40
    im, d, p = _panel(W, h)
    y = p + 60
    for line in tl:
        d.text((p + 70, y), line, font=ft, fill=WHITE)
        y += 92
    if sl:
        y += 14
        for line in sl:
            d.text((p + 70, y), line, font=fs, fill=MARKER)
            y += 56
    return im


def card_bullets(title, items, W=940):
    tmp = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    ft, fi = font("bold", 62), font("regular", 46)
    tl = wrap(tmp, title, ft, W - 120)[:2]
    rows = [wrap(tmp, it, fi, W - 190)[:2] for it in items[:4]]
    h = 60 + len(tl) * 76 + 24 + sum(len(r) * 58 + 22 for r in rows) + 30
    im, d, p = _panel(W, h)
    y = p + 50
    for line in tl:
        d.text((p + 70, y), line, font=ft, fill=MARKER)
        y += 76
    y += 24
    for r in rows:
        d.ellipse([p + 74, y + 18, p + 96, y + 40], fill=TEAL)
        for line in r:
            d.text((p + 120, y), line, font=fi, fill=WHITE)
            y += 58
        y += 22
    return im


def card_diagram(title, items, W=960):
    items = [str(i) for i in items[:5]] or ["Input", "Model", "Output"]
    tmp = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    ft, fb = font("bold", 56), font("bold", 42)
    tl = wrap(tmp, title, ft, W - 120)[:2] if title else []
    box_h, gap = 104, 56
    h = 50 + len(tl) * 70 + 20 + len(items) * box_h + (len(items) - 1) * gap + 50
    im, d, p = _panel(W, h, accent=False)
    y = p + 44
    for line in tl:
        d.text((p + (W - d.textlength(line, font=ft)) / 2, y), line, font=ft, fill=MARKER)
        y += 70
    y += 20
    bx0, bx1 = p + 120, p + W - 120
    for i, it in enumerate(items):
        fill = MARKER if i == len(items) - 1 else (255, 255, 255, 255)
        d.rounded_rectangle([bx0, y, bx1, y + box_h], 24, fill=fill)
        txt = wrap(d, it, fb, bx1 - bx0 - 40)[0]
        d.text((bx0 + (bx1 - bx0 - d.textlength(txt, font=fb)) / 2, y + 28), txt, font=fb, fill=INK_SOLID)
        if i < len(items) - 1:
            cx = p + W / 2
            d.line([cx, y + box_h + 6, cx, y + box_h + gap - 10], fill=TEAL, width=8)
            d.polygon([(cx - 18, y + box_h + gap - 24), (cx + 18, y + box_h + gap - 24),
                       (cx, y + box_h + gap - 4)], fill=TEAL)
        y += box_h + gap
    return im


KW = r"\b(?:import|from|def|return|for|in|if|else|elif|class|print|as|with|True|False|None|lambda)\b"
SPLIT = re.compile(r"(\s+|" + KW + r"|#.*$|'[^']*'|\"[^\"]*\")")


def card_code(title, code, W=960):
    lines = str(code).replace("\t", "    ").splitlines()[:9] or ["# code"]
    ft = font("bold", 44)
    size = 36
    tmp = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    while size > 22 and max(tmp.textlength(l, font=font("mono", size)) for l in lines) > W - 90:
        size -= 2
    fm = font("mono", size)
    h = 70 + 50 + len(lines) * 50 + 50
    im, d, p = _panel(W, h, fill=CODE_BG, accent=False)
    for i, c in enumerate([(255, 95, 86), (255, 189, 46), (39, 201, 63)]):
        d.ellipse([p + 34 + i * 40, p + 32, p + 58 + i * 40, p + 56], fill=c + (255,))
    d.text((p + 170, p + 22), (title or "python")[:30], font=ft, fill=(200, 205, 220, 255))
    y = p + 110
    for line in lines:
        x = p + 44
        for tok in SPLIT.split(line):
            if not tok:
                continue
            col = WHITE
            if re.fullmatch(KW, tok):
                col = (255, 121, 198, 255)
            elif tok.startswith("#"):
                col = (120, 130, 150, 255)
            elif tok[:1] in "'\"":
                col = MARKER
            d.text((x, y), tok, font=fm, fill=col)
            x += d.textlength(tok, font=fm)
        y += 50
    return im


def card_cta(title, subtitle, W=900):
    im = card_keyword(title, subtitle or "Follow karo", W)
    return im


def render_overlay(o: dict, path: Path):
    t = o["type"]
    if t == "bullets":
        im = card_bullets(o.get("title", ""), o.get("items", []))
    elif t == "diagram":
        im = card_diagram(o.get("title", ""), o.get("items", []))
    elif t == "code":
        im = card_code(o.get("title", ""), o.get("code", ""))
    elif t == "cta":
        im = card_cta(o.get("title", ""), o.get("subtitle", ""))
    else:
        im = card_keyword(o.get("title", ""), o.get("subtitle", ""))
    if im.height > 1000:  # caption area ko bachao
        r = 1000 / im.height
        im = im.resize((int(im.width * r), 1000), Image.LANCZOS)
    im.save(path)
    return im.size


def make_thumbnail(frame: Path, text: str, out: Path, W=1080, H=1920):
    im = Image.open(frame).convert("RGB")
    r = max(W / im.width, H / im.height)
    im = im.resize((int(im.width * r), int(im.height * r)), Image.LANCZOS)
    x, y = (im.width - W) // 2, (im.height - H) // 2
    im = im.crop((x, y, x + W, y + H)).convert("RGBA")
    grad = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gd = ImageDraw.Draw(grad)
    for i in range(700):
        gd.line([0, i, W, i], fill=(0, 0, 0, int(170 * (1 - i / 700))))
    im.alpha_composite(grad)
    d = ImageDraw.Draw(im)
    fnt = font("bold", 120)
    lines = wrap(d, text.upper(), fnt, W - 140)[:3]
    yy = 170
    for line in lines:
        tw = d.textlength(line, font=fnt)
        d.rounded_rectangle([(W - tw) / 2 - 30, yy - 10, (W + tw) / 2 + 30, yy + 140], 20, fill=MARKER)
        d.text(((W - tw) / 2, yy), line, font=fnt, fill=INK_SOLID)
        yy += 170
    im.convert("RGB").save(out, quality=92)


# ---------- graphic icons ----------
def icon_badge(name: str, label: str, size: int):
    """Apna graphic icon (icons.py) white rounded card pe + chhota label."""
    from .graphics import get_icon
    im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([8, 12, size - 4, size - 2], int(size * .22), fill=(0, 0, 0, 80))
    d.rounded_rectangle([4, 4, size - 8, size - 8], int(size * .22), fill=(255, 255, 255, 250), outline=MARKER, width=7)
    ic_size = int(size * (0.56 if label else 0.7))
    ic = get_icon(name, ic_size)
    if ic is not None:
        im.alpha_composite(ic, ((size - 4 - ic_size) // 2, int(size * (0.1 if label else 0.13))))
    if label:
        fnt = font("bold", max(20, int(size * 0.13)))
        t = label[:12]
        while d.textlength(t, font=fnt) > size - 36 and len(t) > 3:
            t = t[:-1]
        tw = d.textlength(t, font=fnt)
        d.text(((size - 4 - tw) / 2, size * 0.7), t, font=fnt, fill=INK_SOLID)
    return im
