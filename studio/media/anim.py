"""Motion Graphics Agent: har overlay ko animated PNG sequence me render karta hai.
- keyword: panel pop + words ek ek karke + marker underline sweep
- bullets: points ek ek karke slide-in (pop sound har point pe)
- diagram: boxes ek ek karke pop + arrows grow hote hain (flow samajh aata hai)
- code: typewriter effect (typing sound)
- big_word: bara lafz screen pe slam (impact sound + flash + shake renderer karta hai)
- cta: pop + pulse (ding)
Sirf entrance frames bante hain; renderer last frame ko hold karta hai (tpad) — fast on low-end PCs."""
import math
from pathlib import Path
from PIL import Image, ImageDraw
from .visuals import font, wrap, _panel, INK, INK_SOLID, MARKER, WHITE, TEAL, CODE_BG, SPLIT, KW
import re


# ---------- easing ----------
def clamp01(x):
    return max(0.0, min(1.0, x))


def ease_out(x):
    x = clamp01(x)
    return 1 - (1 - x) ** 3


def ease_back(x):
    x = clamp01(x)
    c1 = 1.70158
    return 1 + (c1 + 1) * (x - 1) ** 3 + c1 * (x - 1) ** 2


# ---------- sprite engine ----------
class Sprite:
    def __init__(self, img, x, y, at, kind="fade", dur=0.25, axis="x"):
        self.img, self.x, self.y, self.at, self.kind, self.dur, self.axis = img, x, y, at, kind, dur, axis

    def end(self):
        return self.at + self.dur


def _alpha(img, a):
    if a >= 0.999:
        return img
    im = img.copy()
    im.putalpha(im.getchannel("A").point(lambda v: int(v * a)))
    return im


def _draw_sprite(layer, sp, t):
    p = (t - sp.at) / sp.dur
    if p <= 0:
        return
    img, x, y = sp.img, sp.x, sp.y
    if sp.kind == "fade":
        img = _alpha(img, ease_out(p))
    elif sp.kind == "slide":
        img = _alpha(img, ease_out(p * 1.4))
        x = int(x - 50 * (1 - ease_out(p)))
    elif sp.kind == "pop":
        s = 0.4 + 0.6 * ease_back(p)
        w, h = max(1, int(img.width * s)), max(1, int(img.height * s))
        cx, cy = x + img.width / 2, y + img.height / 2
        img = _alpha(img.resize((w, h), Image.BILINEAR), ease_out(p * 2))
        x, y = int(cx - w / 2), int(cy - h / 2)
    elif sp.kind == "wipe":
        f = ease_out(p) if sp.axis == "y" else clamp01(p)
        if sp.axis == "x":
            img = img.crop((0, 0, max(1, int(img.width * f)), img.height))
        else:
            img = img.crop((0, 0, img.width, max(1, int(img.height * f))))
    elif sp.kind == "growy":              # neeche se upar ugta hai (bar chart)
        f = ease_back(p) if p < 1 else 1.0
        f = clamp01(f)
        hh = max(1, int(img.height * f))
        img = img.crop((0, img.height - hh, img.width, img.height))
        y = y + (sp.img.height - hh)
    elif sp.kind == "slam":
        s = 1 + 0.9 * (1 - ease_out(p * 1.2))
        w, h = int(img.width * s), int(img.height * s)
        cx, cy = x + img.width / 2, y + img.height / 2
        img = _alpha(img.resize((w, h), Image.BILINEAR), ease_out(p * 3))
        x, y = int(cx - w / 2), int(cy - h / 2)
    layer.alpha_composite(img, (max(0, x), max(0, y)),
                          (max(0, -x), max(0, -y)))


def _text_sprite(text, fnt, fill, stroke=0, stroke_fill=None):
    d = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    l, t, r, b = d.textbbox((0, 0), text, font=fnt, stroke_width=stroke)
    im = Image.new("RGBA", (r - l + 4, b - t + 4), (0, 0, 0, 0))
    ImageDraw.Draw(im).text((-l + 2, -t + 2), text, font=fnt, fill=fill, stroke_width=stroke,
                            stroke_fill=stroke_fill)
    return im


class Card:
    MARGIN = 40

    def __init__(self, panel=None, panel_pad=0, pop_panel=True):
        self.panel, self.pad, self.sprites, self.events = panel, panel_pad, [], []
        self.pop_panel = pop_panel
        self.pulse = False
        self.min_size = (0, 0)

    def size(self):
        if self.panel is not None:
            w, h = self.panel.size
        else:
            w = max(s.x + s.img.width for s in self.sprites)
            h = max(s.y + s.img.height for s in self.sprites)
            w, h = max(w, self.min_size[0]), max(h, self.min_size[1])
        return w + 2 * self.MARGIN, h + 2 * self.MARGIN

    def length(self):
        return max([0.35] + [s.end() for s in self.sprites]) + 0.05

    def frame(self, t):
        W, H = self.size()
        m = self.MARGIN
        layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        if self.panel is not None:
            layer.alpha_composite(self.panel, (m, m))
        for sp in self.sprites:
            moved = Sprite(sp.img, sp.x + m, sp.y + m, sp.at, sp.kind, sp.dur, sp.axis)
            _draw_sprite(layer, moved, t)
        s = 1.0
        a = 1.0
        if self.pop_panel and self.panel is not None:
            s = 0.82 + 0.18 * ease_back(t / 0.32)
            a = ease_out(t / 0.15)
        if self.pulse and t > 0.5:
            s *= 1 + 0.025 * math.sin(2 * math.pi * 1.4 * (t - 0.5))
        if abs(s - 1) > 0.002:
            w, h = max(1, int(W * s)), max(1, int(H * s))
            sc = layer.resize((w, h), Image.BILINEAR)
            layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            layer.alpha_composite(sc, (max(0, (W - w) // 2), max(0, (H - h) // 2)),
                                  (max(0, (w - W) // 2), max(0, (h - H) // 2)))
        return _alpha(layer, a)


# ---------- card builders ----------
def build_keyword(o, W=940):
    ft, fs = font("bold", 76), font("regular", 44)
    d = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    rsv = int(o.get("_reserve", 0))
    lines = wrap(d, o.get("title", ""), ft, W - 120 - rsv)[:3]
    subs = wrap(d, o.get("subtitle", ""), fs, W - 120 - rsv)[:2] if o.get("subtitle") else []
    h = 70 + len(lines) * 92 + (34 + len(subs) * 56 if subs else 0) + 50
    panel, _, p = _panel(W, h)
    c = Card(panel, p)
    c.events.append((0.0, "whoosh"))
    t, y = 0.16, p + 60
    for line in lines:
        x = p + 70
        for word in line.split():
            spr = _text_sprite(word, ft, WHITE)
            c.sprites.append(Sprite(spr, x, y + 8, t, "slide", 0.2))
            x += int(d.textlength(word + " ", font=ft))
            t += 0.07
        last_w = x - (p + 70)
        y += 92
    bar = Image.new("RGBA", (max(10, last_w - 20), 12), MARKER)
    c.sprites.append(Sprite(bar, p + 70, y - 6, t, "wipe", 0.3, "x"))
    y += 34
    for line in subs:
        c.sprites.append(Sprite(_text_sprite(line, fs, MARKER), p + 70, y, t + 0.2, "fade", 0.25))
        y += 56
    return c


def build_bullets(o, dur, W=940):
    ft, fi = font("bold", 62), font("regular", 46)
    d = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    rsv = int(o.get("_reserve", 0))
    title = wrap(d, o.get("title", ""), ft, W - 120 - rsv)[:2]
    items = [wrap(d, it, fi, W - 190)[:2] for it in (o.get("items") or [])[:4]]
    h = 60 + len(title) * 76 + 24 + sum(len(r) * 58 + 22 for r in items) + 30
    panel, _, p = _panel(W, h)
    c = Card(panel, p)
    c.events.append((0.0, "whoosh"))
    y = p + 50
    for line in title:
        c.sprites.append(Sprite(_text_sprite(line, ft, MARKER), p + 70, y, 0.12, "fade", 0.2))
        y += 76
    y += 24
    n = max(1, len(items))
    stag = max(0.3, min(0.9, (dur * 0.7 - 0.45) / n))
    for i, rows in enumerate(items):
        at = 0.45 + i * stag
        dot = Image.new("RGBA", (24, 24), (0, 0, 0, 0))
        ImageDraw.Draw(dot).ellipse([0, 0, 23, 23], fill=TEAL)
        c.sprites.append(Sprite(dot, p + 74, y + 18, at, "pop", 0.25))
        for r in rows:
            c.sprites.append(Sprite(_text_sprite(r, fi, WHITE), p + 120, y + 6, at + 0.05, "slide", 0.25))
            y += 58
        y += 22
        c.events.append((at, "tick"))
    return c


def build_diagram(o, dur, W=960):
    items = [str(i) for i in (o.get("items") or [])[:5]] or ["Input", "Model", "Output"]
    ft, fb = font("bold", 56), font("bold", 42)
    d = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    title = wrap(d, o.get("title", ""), ft, W - 120)[:2] if o.get("title") else []
    box_h, gap = 104, 56
    h = 50 + len(title) * 70 + 20 + len(items) * box_h + (len(items) - 1) * gap + 50
    panel, _, p = _panel(W, h, accent=False)
    c = Card(panel, p)
    c.events.append((0.0, "whoosh"))
    y = p + 44
    for line in title:
        spr = _text_sprite(line, ft, MARKER)
        c.sprites.append(Sprite(spr, p + (W - spr.width) // 2, y, 0.12, "fade", 0.2))
        y += 70
    y += 20
    n = len(items)
    stag = max(0.35, min(1.0, (dur * 0.75 - 0.4) / n))
    bw = W - 240
    for i, it in enumerate(items):
        at = 0.4 + i * stag
        box = Image.new("RGBA", (bw, box_h), (0, 0, 0, 0))
        bd = ImageDraw.Draw(box)
        bd.rounded_rectangle([0, 0, bw - 1, box_h - 1], 24, fill=MARKER if i == n - 1 else WHITE)
        txt = wrap(bd, it, fb, bw - 40)[0]
        bd.text(((bw - bd.textlength(txt, font=fb)) / 2, 28), txt, font=fb, fill=INK_SOLID)
        c.sprites.append(Sprite(box, p + 120, y, at, "pop", 0.3))
        c.events.append((at, "tick"))
        if i < n - 1:
            arrow = Image.new("RGBA", (40, gap - 8), (0, 0, 0, 0))
            ad = ImageDraw.Draw(arrow)
            ad.line([20, 0, 20, gap - 26], fill=TEAL, width=8)
            ad.polygon([(2, gap - 30), (38, gap - 30), (20, gap - 9)], fill=TEAL)
            c.sprites.append(Sprite(arrow, p + W // 2 - 20, y + box_h + 4, at + 0.2, "wipe",
                                    max(0.2, stag - 0.25), "y"))
        y += box_h + gap
    return c


def build_diagram_h(o, dur, W=980):
    """Wide-short zone ke liye: boxes ek line me  [A] → [B] → [C]."""
    items = [str(i) for i in (o.get("items") or [])[:4]] or ["Input", "Model", "Output"]
    n = len(items)
    ft = font("bold", 48)
    d = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    title = wrap(d, o.get("title", ""), ft, W - 100)[:1] if o.get("title") else []
    arrow_w = 56
    bw = int((W - 60 - (n - 1) * arrow_w) / n)
    size = 40
    while size > 24 and any(len(wrap(d, it, font("bold", size), bw - 24)) > 2 for it in items):
        size -= 2
    fb = font("bold", size)
    box_h = int(size * 2.6) + 30
    h = 40 + (64 if title else 0) + box_h + 40
    panel, _, p = _panel(W, h, accent=False)
    c = Card(panel, p)
    c.events.append((0.0, "whoosh"))
    y = p + 30
    if title:
        spr = _text_sprite(title[0], ft, MARKER)
        c.sprites.append(Sprite(spr, p + (W - spr.width) // 2, y, 0.12, "fade", 0.2))
        y += 64
    stag = max(0.35, min(1.0, (dur * 0.75 - 0.4) / n))
    x = p + 30
    for i, it in enumerate(items):
        at = 0.4 + i * stag
        box = Image.new("RGBA", (bw, box_h), (0, 0, 0, 0))
        bd = ImageDraw.Draw(box)
        bd.rounded_rectangle([0, 0, bw - 1, box_h - 1], 22, fill=MARKER if i == n - 1 else WHITE)
        lines = wrap(bd, it, fb, bw - 24)[:2]
        ty = (box_h - len(lines) * size * 1.2) / 2
        for ln in lines:
            bd.text(((bw - bd.textlength(ln, font=fb)) / 2, ty), ln, font=fb, fill=INK_SOLID)
            ty += size * 1.2
        c.sprites.append(Sprite(box, x, y, at, "pop", 0.3))
        c.events.append((at, "tick"))
        if i < n - 1:
            ar = Image.new("RGBA", (arrow_w, 40), (0, 0, 0, 0))
            ad = ImageDraw.Draw(ar)
            ad.line([4, 20, arrow_w - 18, 20], fill=TEAL, width=8)
            ad.polygon([(arrow_w - 22, 4), (arrow_w - 22, 36), (arrow_w - 2, 20)], fill=TEAL)
            c.sprites.append(Sprite(ar, x + bw, y + box_h // 2 - 20, at + 0.2, "wipe", max(0.2, stag - 0.25), "x"))
        x += bw + arrow_w
    return c


def build_code(o, dur, W=960):
    lines = str(o.get("code", "")).replace("\t", "    ").splitlines()[:9] or ["# code"]
    ft = font("bold", 44)
    d = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    size = 36
    while size > 22 and max(d.textlength(l, font=font("mono", size)) for l in lines) > W - 90:
        size -= 2
    fm = font("mono", size)
    lh = int(size * 1.4)
    h = 70 + 50 + len(lines) * lh + 50
    panel, pd, p = _panel(W, h, fill=CODE_BG, accent=False)
    for i, col in enumerate([(255, 95, 86), (255, 189, 46), (39, 201, 63)]):
        pd.ellipse([p + 34 + i * 40, p + 32, p + 58 + i * 40, p + 56], fill=col + (255,))
    pd.text((p + 170, p + 22), (o.get("title") or "python")[:30], font=ft, fill=(200, 205, 220, 255))
    c = Card(panel, p)
    c.events.append((0.0, "whoosh"))
    total_chars = sum(len(l) for l in lines) or 1
    type_time = min(max(0.8, dur * 0.6), 3.0)
    at, y = 0.3, p + 110
    for line in lines:
        spr = Image.new("RGBA", (W - 60, lh), (0, 0, 0, 0))
        sd = ImageDraw.Draw(spr)
        x = 0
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
            sd.text((x, 0), tok, font=fm, fill=col)
            x += sd.textlength(tok, font=fm)
        if x > 0:
            spr = spr.crop((0, 0, int(x) + 4, lh))
            dt = type_time * len(line) / total_chars
            c.sprites.append(Sprite(spr, p + 44, y, at, "wipe", max(0.05, dt), "x"))
            at += dt
        y += lh
    return c


def build_big_word(o):
    text = (o.get("title") or "").upper()[:22]
    size = 150
    d = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    while size > 70 and d.textlength(text, font=font("bold", size)) > 960:
        size -= 6
    spr = _text_sprite(text, font("bold", size), MARKER, stroke=10, stroke_fill=INK_SOLID)
    pad = int(spr.width * 0.5)
    c = Card(None)
    c.sprites.append(Sprite(spr, pad, pad // 2, 0.0, "slam", 0.28))
    if o.get("subtitle"):
        sub = _text_sprite(o["subtitle"], font("bold", 48), WHITE, stroke=5, stroke_fill=INK_SOLID)
        c.sprites.append(Sprite(sub, pad + (spr.width - sub.width) // 2, pad // 2 + spr.height + 20,
                                0.25, "fade", 0.2))
    c.events.append((0.0, "impact"))
    c.min_size = (2 * pad + spr.width, pad + spr.height + 110)
    return c


def build_cta(o, W=900):
    c = build_keyword({"title": o.get("title", ""), "subtitle": o.get("subtitle") or "Follow karo"}, W)
    c.events = [(0.15, "ding")]
    c.pulse = True
    return c


def build_icon(o, size=210):
    from .visuals import icon_badge
    img = icon_badge(o.get("icon", ""), o.get("label", ""), size)
    c = Card(None)
    c.sprites.append(Sprite(img, 20, 20, 0.0, "pop", 0.35))
    c.min_size = (size + 40, size + 40)
    c.events.append((0.0, "tick"))
    return c


def render_animated(o: dict, outdir: Path, fps: int, zone=None):
    """PNG frames likho. Return: {"frames", "w", "h", "events"} (events = (rel_time, sfx))."""
    from . import graphics
    dur = float(o["end"]) - float(o["start"])
    t = o["type"]
    z = zone or (1000, 600)
    if o.get("icon") and t in ("keyword", "bullets"):
        o = {**o, "_reserve": 130}               # icon ke liye jagah chhodo, title se na takraye
    if t in graphics.BUILDERS:
        card = graphics.BUILDERS[t](o, dur, z)
    elif t == "bullets":
        card = build_bullets(o, dur)
    elif t == "code":
        card = build_code(o, dur)
    elif t == "big_word":
        card = build_big_word(o)
    elif t == "cta":
        card = build_cta(o)
    elif t == "icon":
        card = build_icon(o, int(o.get("size", 210)))
    else:
        card = build_keyword(o)
    if o.get("icon") and t in ("keyword", "bullets") and card.panel is not None:   # header icon (runtime, Iconify)
        ic = graphics.get_icon(o["icon"], 96)
        if ic is not None:
            w, _h = card.panel.size
            card.sprites.append(Sprite(ic, w - 30 - 96 - 36, 54, 0.35, "pop", 0.3))
    length = min(dur, dur if card.pulse else card.length())
    n = max(2, int(math.ceil(length * fps)) + 1)
    outdir.mkdir(parents=True, exist_ok=True)
    for old in outdir.glob("*.png"):
        old.unlink()
    for i in range(n):
        card.frame(i / fps).save(outdir / f"{i:04d}.png", compress_level=1)
    w, h = card.size()
    return {"frames": n, "w": w, "h": h, "events": [e for e in card.events if e[0] < dur]}
