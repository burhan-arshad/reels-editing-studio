"""Graphic Icons Agent: apni flat-style icon library (koi emoji / download nahi).
Har icon Pillow se 4x size pe draw hota hai phir downscale (smooth edges). Brand colors: ink, yellow, teal."""
import math
from PIL import Image, ImageDraw

INK = (22, 33, 62, 255)
YEL = (255, 210, 63, 255)
TEAL = (31, 160, 145, 255)
RED = (214, 69, 69, 255)
WHITE = (255, 255, 255, 255)
SOFT = (226, 233, 244, 255)


def _w(s):
    return max(2, int(s * 0.055))


def brain(d, s):
    w = _w(s)
    blobs = [(.34, .36, .16), (.5, .28, .16), (.66, .36, .16), (.72, .54, .15), (.58, .66, .16),
             (.42, .66, .16), (.28, .54, .15), (.5, .48, .2)]
    for cx, cy, r in blobs:      # pehle mota outline, phir fill -> saaf union outline
        d.ellipse([s * (cx - r) - w, s * (cy - r) - w, s * (cx + r) + w, s * (cy + r) + w], fill=INK)
    for cx, cy, r in blobs:
        d.ellipse([s * (cx - r), s * (cy - r), s * (cx + r), s * (cy + r)], fill=YEL)
    d.line([s * .5, s * .16, s * .5, s * .8], fill=INK, width=w)
    lw = max(2, w - 1)
    for box in ([.24, .36, .4, .5], [.3, .56, .44, .7], [.6, .36, .76, .5], [.56, .56, .7, .7]):
        d.arc([s * v for v in box], 200, 340, fill=INK, width=lw)


def robot(d, s):
    w = _w(s)
    d.line([s * .5, s * .14, s * .5, s * .26], fill=INK, width=w)
    d.ellipse([s * .44, s * .08, s * .56, s * .2], fill=YEL, outline=INK, width=w)
    d.rounded_rectangle([s * .2, s * .26, s * .8, s * .72], int(s * .1), fill=SOFT, outline=INK, width=w)
    for x in (.36, .64):
        d.ellipse([s * (x - .07), s * .38, s * (x + .07), s * .52], fill=TEAL, outline=INK, width=w)
    d.rounded_rectangle([s * .36, s * .58, s * .64, s * .64], 4, fill=INK)
    d.rectangle([s * .1, s * .4, s * .2, s * .56], fill=INK)
    d.rectangle([s * .8, s * .4, s * .9, s * .56], fill=INK)


def data(d, s):
    w = _w(s)
    x0, x1 = s * .22, s * .78
    for y in (.62, .44, .26):
        d.rectangle([x0, s * y, x1, s * (y + .14)], fill=YEL if y != .44 else TEAL)
        d.ellipse([x0, s * (y + .06), x1, s * (y + .22)], fill=YEL if y != .44 else TEAL, outline=INK, width=w)
    d.ellipse([x0, s * .16, x1, s * .34], fill=SOFT, outline=INK, width=w)
    d.line([x0, s * .25, x0, s * .76], fill=INK, width=w)
    d.line([x1, s * .25, x1, s * .76], fill=INK, width=w)


def chart(d, s):
    w = _w(s)
    for i, (h, c) in enumerate([(.3, TEAL), (.48, YEL), (.66, TEAL)]):
        x = s * (.2 + i * .22)
        d.rounded_rectangle([x, s * (.8 - h), x + s * .16, s * .8], int(s * .03), fill=c, outline=INK, width=w)
    d.line([s * .12, s * .82, s * .88, s * .82], fill=INK, width=w)


def growth(d, s):
    w = _w(s) + 1
    pts = [(.14, .76), (.36, .54), (.52, .64), (.8, .3)]
    d.line([(s * x, s * y) for x, y in pts], fill=TEAL, width=w * 2, joint="curve")
    d.polygon([(s * .86, s * .22), (s * .68, s * .26), (s * .82, s * .4)], fill=TEAL)
    d.line([s * .12, s * .84, s * .88, s * .84], fill=INK, width=_w(s))


def gear(d, s):
    cx = cy = s / 2
    pts = []
    for i in range(16):
        a = i * math.pi / 8
        r = s * (.4 if i % 2 == 0 else .3)
        for da in (-0.17, 0.17):
            pts.append((cx + r * math.cos(a + da), cy + r * math.sin(a + da)))
    d.polygon(pts, fill=YEL, outline=INK, width=_w(s))
    d.ellipse([cx - s * .12, cy - s * .12, cx + s * .12, cy + s * .12], fill=WHITE, outline=INK, width=_w(s))


def bulb(d, s):
    w = _w(s)
    d.ellipse([s * .26, s * .14, s * .74, s * .62], fill=YEL, outline=INK, width=w)
    d.rectangle([s * .38, s * .58, s * .62, s * .74], fill=SOFT, outline=INK, width=w)
    d.line([s * .4, s * .8, s * .6, s * .8], fill=INK, width=w)
    for a in (-60, -30, 0, 30, 60):
        r = math.radians(a - 90)
        d.line([s * .5 + s * .32 * math.cos(r), s * .38 + s * .32 * math.sin(r),
                s * .5 + s * .42 * math.cos(r), s * .38 + s * .42 * math.sin(r)], fill=TEAL, width=w)


def target(d, s):
    w = _w(s)
    for r, c in [(.38, RED), (.27, WHITE), (.16, RED), (.06, WHITE)]:
        d.ellipse([s * (.5 - r), s * (.5 - r), s * (.5 + r), s * (.5 + r)], fill=c, outline=INK, width=w)


def check(d, s):
    d.ellipse([s * .12, s * .12, s * .88, s * .88], fill=TEAL, outline=INK, width=_w(s))
    d.line([(s * .3, s * .52), (s * .44, s * .66), (s * .7, s * .36)], fill=WHITE, width=_w(s) * 2, joint="curve")


def cross(d, s):
    d.ellipse([s * .12, s * .12, s * .88, s * .88], fill=RED, outline=INK, width=_w(s))
    for a, b in [((.33, .33), (.67, .67)), ((.67, .33), (.33, .67))]:
        d.line([s * a[0], s * a[1], s * b[0], s * b[1]], fill=WHITE, width=_w(s) * 2)


def warning(d, s):
    d.polygon([(s * .5, s * .12), (s * .9, s * .84), (s * .1, s * .84)], fill=YEL, outline=INK, width=_w(s))
    d.rounded_rectangle([s * .46, s * .36, s * .54, s * .62], 4, fill=INK)
    d.ellipse([s * .45, s * .68, s * .55, s * .78], fill=INK)


def book(d, s):
    w = _w(s)
    d.polygon([(s * .5, s * .28), (s * .12, s * .2), (s * .12, s * .76), (s * .5, s * .84)], fill=SOFT, outline=INK, width=w)
    d.polygon([(s * .5, s * .28), (s * .88, s * .2), (s * .88, s * .76), (s * .5, s * .84)], fill=YEL, outline=INK, width=w)
    for y in (.4, .52, .64):
        d.line([s * .2, s * (y - .04), s * .42, s * y], fill=INK, width=max(2, w // 2))


def laptop(d, s):
    w = _w(s)
    d.rounded_rectangle([s * .2, s * .2, s * .8, s * .62], int(s * .04), fill=INK)
    d.rectangle([s * .25, s * .25, s * .75, s * .57], fill=TEAL)
    d.polygon([(s * .1, s * .72), (s * .9, s * .72), (s * .82, s * .64), (s * .18, s * .64)], fill=SOFT, outline=INK, width=w)


def phone(d, s):
    w = _w(s)
    d.rounded_rectangle([s * .3, s * .1, s * .7, s * .9], int(s * .08), fill=INK)
    d.rounded_rectangle([s * .34, s * .18, s * .66, s * .76], int(s * .03), fill=YEL)
    d.ellipse([s * .46, s * .79, s * .54, s * .87], fill=WHITE)


def code(d, s):
    w = _w(s) + 2
    d.rounded_rectangle([s * .1, s * .18, s * .9, s * .82], int(s * .08), fill=INK)
    d.line([(s * .36, s * .34), (s * .22, s * .5), (s * .36, s * .66)], fill=YEL, width=w, joint="curve")
    d.line([(s * .64, s * .34), (s * .78, s * .5), (s * .64, s * .66)], fill=YEL, width=w, joint="curve")
    d.line([s * .55, s * .3, s * .45, s * .7], fill=TEAL, width=w)


def cloud(d, s):
    w = _w(s)
    for box in ([.14, .42, .44, .72], [.3, .26, .66, .62], [.52, .38, .86, .72]):
        d.ellipse([s * v for v in box], fill=SOFT, outline=INK, width=w)
    d.rectangle([s * .3, s * .5, s * .7, s * .71], fill=SOFT)
    d.line([s * .29, s * .72, s * .7, s * .72], fill=INK, width=w)


def lock(d, s):
    w = _w(s) + 2
    d.arc([s * .3, s * .14, s * .7, s * .58], 180, 360, fill=INK, width=w)
    d.line([s * .3, s * .36, s * .3, s * .46], fill=INK, width=w)
    d.line([s * .7, s * .36, s * .7, s * .46], fill=INK, width=w)
    d.rounded_rectangle([s * .2, s * .44, s * .8, s * .86], int(s * .06), fill=YEL, outline=INK, width=_w(s))
    d.ellipse([s * .45, s * .56, s * .55, s * .66], fill=INK)
    d.rectangle([s * .48, s * .62, s * .52, s * .74], fill=INK)


def person(d, s):
    w = _w(s)
    d.ellipse([s * .34, s * .14, s * .66, s * .46], fill=YEL, outline=INK, width=w)
    d.pieslice([s * .16, s * .52, s * .84, s * 1.1], 180, 360, fill=TEAL, outline=INK, width=w)


def money(d, s):
    w = _w(s)
    d.ellipse([s * .14, s * .14, s * .86, s * .86], fill=YEL, outline=INK, width=w)
    d.ellipse([s * .24, s * .24, s * .76, s * .76], outline=INK, width=max(2, w // 2))
    from .visuals import font
    f = font("bold", int(s * .26))
    t = "Rs"
    d.text((s * .5 - d.textlength(t, font=f) / 2, s * .34), t, font=f, fill=INK)


def clock(d, s):
    w = _w(s)
    d.ellipse([s * .14, s * .14, s * .86, s * .86], fill=WHITE, outline=INK, width=w)
    d.line([s * .5, s * .5, s * .5, s * .26], fill=INK, width=w)
    d.line([s * .5, s * .5, s * .68, s * .6], fill=TEAL, width=w)
    d.ellipse([s * .46, s * .46, s * .54, s * .54], fill=INK)


def search(d, s):
    w = _w(s) + 2
    d.line([s * .6, s * .6, s * .86, s * .86], fill=INK, width=w * 2)
    d.ellipse([s * .14, s * .14, s * .66, s * .66], fill=SOFT, outline=INK, width=w)
    d.arc([s * .24, s * .24, s * .56, s * .56], 200, 260, fill=WHITE, width=w)


def network(d, s):
    w = max(2, int(_w(s) * 0.7))
    layers = [[.3, .7], [.2, .5, .8], [.5]]
    xs = [.18, .5, .82]
    nodes = [[(s * xs[i], s * y) for y in ys] for i, ys in enumerate(layers)]
    for a, b in zip(nodes, nodes[1:]):
        for p in a:
            for q in b:
                d.line([p, q], fill=INK, width=w)
    r = s * .095
    for i, layer in enumerate(nodes):
        for x, y in layer:
            d.ellipse([x - r, y - r, x + r, y + r], fill=[TEAL, YEL, RED][i], outline=INK, width=_w(s))


def chat(d, s):
    w = _w(s)
    d.rounded_rectangle([s * .12, s * .18, s * .88, s * .66], int(s * .12), fill=YEL, outline=INK, width=w)
    d.polygon([(s * .28, s * .64), (s * .26, s * .84), (s * .46, s * .64)], fill=YEL, outline=INK)
    d.line([s * .29, s * .645, s * .45, s * .645], fill=YEL, width=w + 2)
    for x in (.34, .5, .66):
        d.ellipse([s * (x - .05), s * .37, s * (x + .05), s * .47], fill=INK)


def image(d, s):
    w = _w(s)
    d.rounded_rectangle([s * .12, s * .18, s * .88, s * .82], int(s * .06), fill=SOFT, outline=INK, width=w)
    d.polygon([(s * .16, s * .78), (s * .42, s * .44), (s * .6, s * .66), (s * .7, s * .54), (s * .84, s * .78)], fill=TEAL)
    d.ellipse([s * .62, s * .26, s * .76, s * .4], fill=YEL, outline=INK, width=max(2, w // 2))


def star(d, s):
    pts = []
    for i in range(10):
        r = s * (.4 if i % 2 == 0 else .17)
        a = -math.pi / 2 + i * math.pi / 5
        pts.append((s / 2 + r * math.cos(a), s * .53 + r * math.sin(a)))
    d.polygon(pts, fill=YEL, outline=INK, width=_w(s))


def eye(d, s):
    w = _w(s)
    d.ellipse([s * .1, s * .28, s * .9, s * .72], fill=WHITE, outline=INK, width=w)
    d.ellipse([s * .36, s * .34, s * .64, s * .62], fill=TEAL, outline=INK, width=w)
    d.ellipse([s * .45, s * .43, s * .55, s * .53], fill=INK)


def question(d, s):
    d.ellipse([s * .12, s * .12, s * .88, s * .88], fill=YEL, outline=INK, width=_w(s))
    from .visuals import font
    f = font("bold", int(s * .5))
    d.text((s * .5 - d.textlength("?", font=f) / 2, s * .2), "?", font=f, fill=INK)


def rocket(d, s):
    w = _w(s)
    d.polygon([(s * .3, s * .62), (s * .16, s * .8), (s * .38, s * .74)], fill=RED, outline=INK)
    d.polygon([(s * .7, s * .62), (s * .84, s * .8), (s * .62, s * .74)], fill=RED, outline=INK)
    d.ellipse([s * .32, s * .1, s * .68, s * .84], fill=SOFT, outline=INK, width=w)
    d.ellipse([s * .42, s * .3, s * .58, s * .46], fill=TEAL, outline=INK, width=w)
    d.polygon([(s * .42, s * .84), (s * .5, s * .98), (s * .58, s * .84)], fill=YEL)


ICONS = {
    "brain": brain, "robot": robot, "data": data, "chart": chart, "growth": growth, "gear": gear,
    "idea": bulb, "target": target, "check": check, "cross": cross, "warning": warning, "book": book,
    "laptop": laptop, "phone": phone, "code": code, "cloud": cloud, "lock": lock, "person": person,
    "money": money, "clock": clock, "search": search, "network": network, "chat": chat, "image": image,
    "star": star, "eye": eye, "question": question, "rocket": rocket,
}
ALIASES = {"ai": "robot", "neural": "network", "model": "network", "bulb": "idea", "lightbulb": "idea",
           "database": "data", "dataset": "data", "graph": "chart", "stats": "chart", "settings": "gear",
           "user": "person", "people": "person", "time": "clock", "security": "lock", "computer": "laptop",
           "mobile": "phone", "learn": "book", "study": "book", "photo": "image", "goal": "target",
           "yes": "check", "correct": "check", "no": "cross", "wrong": "cross", "error": "warning",
           "message": "chat", "fast": "rocket", "cost": "money"}


def resolve(name: str):
    n = str(name or "").strip().lower()
    return n if n in ICONS else ALIASES.get(n)


def draw_icon(name: str, size: int) -> Image.Image | None:
    key = resolve(name)
    if not key:
        return None
    big = size * 4
    im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    ICONS[key](ImageDraw.Draw(im), big)
    return im.resize((size, size), Image.LANCZOS)
