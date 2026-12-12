"""Runtime Graphics: Designer agent ke spec (JSON) se animated diagrams banata hai.
flow (auto-layout graph) · cycle · compare · chart (bar/line) · plot (regression/clusters/boundary/overfit)
network (neural net) · formula · definition · timeline · stat.
Sab animated Card/Sprite engine (anim.py) pe — entrance animation + sound events."""
import math
import random
import numpy as np
from PIL import Image, ImageDraw
from .anim import Card, Sprite, _text_sprite
from .visuals import font, wrap, _panel, INK, INK_SOLID, MARKER, WHITE, TEAL
from .icons import INK as ICON_INK, RED, SOFT

_ICON_CACHE = {}


def get_icon(query: str, size: int, color="#16213E"):
    """Pehle Iconify (runtime, internet), warna apni local library. None agar kuch na mile."""
    key = (query, size, color)
    if key in _ICON_CACHE:
        return _ICON_CACHE[key]
    im = None
    if query:
        from ..integrations import iconify
        im = iconify.icon_for(query, size, color)
        if im is None:
            from .icons import draw_icon
            im = draw_icon(query.split()[0] if query else "", size)
    _ICON_CACHE[key] = im
    return im


def _measure(txt, fnt):
    return ImageDraw.Draw(Image.new("RGBA", (1, 1))).textlength(txt, font=fnt)


def _head(c, p, W, title, y=40, size=54, at=0.12):
    """Panel ka title (center, marker color). Returns next y."""
    if not title:
        return y
    d = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    ft = font("bold", size)
    lines = wrap(d, title, ft, W - 120)[:2]
    for ln in lines:
        spr = _text_sprite(ln, ft, MARKER)
        c.sprites.append(Sprite(spr, p + (W - spr.width) // 2, p + y, at, "fade", 0.2))
        y += int(size * 1.25)
    return y + 10


def _arrow(draw, a, b, color, w=7, head=22):
    ang = math.atan2(b[1] - a[1], b[0] - a[0])
    end = (b[0] - head * 0.6 * math.cos(ang), b[1] - head * 0.6 * math.sin(ang))
    draw.line([a, end], fill=color, width=w)
    pts = [(b[0], b[1]), (b[0] - head * math.cos(ang - .45), b[1] - head * math.sin(ang - .45)),
           (b[0] - head * math.cos(ang + .45), b[1] - head * math.sin(ang + .45))]
    draw.polygon(pts, fill=color)


def _edge_sprite(a, b, color=TEAL, label="", w=7):
    pad = 40
    x0, y0 = int(min(a[0], b[0])) - pad, int(min(a[1], b[1])) - pad
    x1, y1 = int(max(a[0], b[0])) + pad, int(max(a[1], b[1])) + pad
    im = Image.new("RGBA", (x1 - x0, y1 - y0), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    _arrow(d, (a[0] - x0, a[1] - y0), (b[0] - x0, b[1] - y0), color, w)
    if label:
        f = font("bold", 26)
        mx, my = (a[0] + b[0]) / 2 - x0, (a[1] + b[1]) / 2 - y0
        tw = _measure(label, f)
        d.rounded_rectangle([mx - tw / 2 - 8, my - 18, mx + tw / 2 + 8, my + 18], 10, fill=WHITE)
        d.text((mx - tw / 2, my - 15), label, font=f, fill=INK_SOLID)
    return im, x0, y0


# ---------------------------------------------------------------- flow
def build_flow(o, dur, zone=(1000, 600), W=980):
    nodes, edges = o["nodes"], o["edges"]
    ids = [n["id"] for n in nodes]
    depth = {i: 0 for i in ids}
    for _ in range(len(ids)):                       # longest-path layering
        for a, b, _l in edges:
            if depth[b] < depth[a] + 1:
                depth[b] = depth[a] + 1
    layers = {}
    for n in nodes:
        layers.setdefault(depth[n["id"]], []).append(n)
    L = len(layers)
    horizontal = zone[1] < zone[0] * 0.8 or L > 4
    title_h = 70 if o.get("title") else 0
    max_h = max(zone[1] * 1.0, 420) - title_h - 90
    fsize = 40
    bw0 = max(180, min(340, int(max(_measure(n["label"], font("bold", fsize)) for n in nodes)) + 80))
    has_lab = any(len(e) > 2 and e[2] for e in edges)
    bh, gap = 92, (120 if has_lab else 80)
    if horizontal:
        k = min(1.0, (W - 80) / (L * bw0 + (L - 1) * gap), max_h / (max(len(v) for v in layers.values()) * (bh + 56)))
    else:
        k = min(1.0, max_h / (L * bh + (L - 1) * gap), (W - 80) / (max(len(v) for v in layers.values()) * (bw0 + 30)))
    k = max(0.55, k)
    bw, bh, gap, fsz = int(bw0 * k), int(bh * k), int(gap * k), max(24, int(fsize * k))
    maxn = max(len(v) for v in layers.values())
    if horizontal:
        inner_w, inner_h = L * bw + (L - 1) * gap, maxn * bh + (maxn - 1) * 56
    else:
        inner_w, inner_h = maxn * bw + (maxn - 1) * 30, L * bh + (L - 1) * gap
    Wp, Hp = max(W, inner_w + 100), inner_h + title_h + 90
    panel, _, p = _panel(Wp, Hp, accent=False)
    c = Card(panel, p)
    c.events.append((0.0, "whoosh"))
    y0 = _head(c, p, Wp, o.get("title"), 34)
    pos = {}
    for li in sorted(layers):
        col = layers[li]
        for ni, n in enumerate(col):
            if horizontal:
                x = p + (Wp - inner_w) // 2 + li * (bw + gap)
                span = len(col) * bh + (len(col) - 1) * 56
                y = p + y0 + 10 + (inner_h - span) // 2 + ni * (bh + 56)
            else:
                span = len(col) * bw + (len(col) - 1) * 30
                x = p + (Wp - span) // 2 + ni * (bw + 30)
                y = p + y0 + 10 + li * (bh + gap)
            pos[n["id"]] = (x, y)
    order = sorted(nodes, key=lambda n: (depth[n["id"]], ids.index(n["id"])))
    stag = max(0.3, min(0.9, (dur * 0.7 - 0.4) / max(1, len(order))))
    t_of = {}
    for i, n in enumerate(order):
        at = 0.4 + i * stag
        t_of[n["id"]] = at
        last = depth[n["id"]] == L - 1
        box = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
        bd = ImageDraw.Draw(box)
        bd.rounded_rectangle([0, 0, bw - 1, bh - 1], int(bh * .25), fill=MARKER if last else WHITE)
        ic = get_icon(n.get("icon"), int(bh * .5)) if n.get("icon") else None
        fnt = font("bold", fsz)
        lines = wrap(bd, n["label"], fnt, bw - (int(bh * .5) + 36 if ic else 28))[:2]
        tx = (int(bh * .5) + 24) if ic else 14
        avail = bw - tx - 10
        ty = (bh - len(lines) * fsz * 1.15) / 2
        for ln in lines:
            bd.text((tx + (avail - bd.textlength(ln, font=fnt)) / 2, ty), ln, font=fnt, fill=INK_SOLID)
            ty += fsz * 1.15
        if ic:
            box.alpha_composite(ic, (14, (bh - ic.height) // 2))
        c.sprites.append(Sprite(box, *pos[n["id"]], at, "pop", 0.3))
        c.events.append((at, "tick"))
    for a, b, lab in edges:
        ax, ay = pos[a]
        bx, by = pos[b]
        if horizontal:
            pa, pb = (ax + bw, ay + bh / 2), (bx - 6, by + bh / 2)
        else:
            pa, pb = (ax + bw / 2, ay + bh), (bx + bw / 2, by - 6)
        spr, ex, ey = _edge_sprite(pa, pb, TEAL, lab)
        c.sprites.append(Sprite(spr, ex, ey, t_of[b] - 0.15, "fade", 0.3))
    return c


# ---------------------------------------------------------------- cycle
def build_cycle(o, dur, zone=(1000, 800), W=900):
    steps = o["steps"]
    n = len(steps)
    R = int(min(300, max(190, zone[1] * 0.32)))
    box_w, box_h = 250, 84
    Hp = 2 * R + box_h + 150 + (60 if o.get("title") else 0)
    panel, _, p = _panel(W, Hp, accent=False)
    c = Card(panel, p)
    c.events.append((0.0, "whoosh"))
    y0 = _head(c, p, W, o.get("title"), 30, 48)
    cx, cy = p + W // 2, p + y0 + R + box_h // 2 + 20
    pts = [(cx + R * math.cos(-math.pi / 2 + i * 2 * math.pi / n), cy + R * math.sin(-math.pi / 2 + i * 2 * math.pi / n))
           for i in range(n)]
    stag = max(0.35, min(0.9, (dur * 0.7 - 0.4) / n))
    f = font("bold", 34)
    for i, (x, y) in enumerate(pts):
        at = 0.4 + i * stag
        box = Image.new("RGBA", (box_w, box_h), (0, 0, 0, 0))
        bd = ImageDraw.Draw(box)
        bd.rounded_rectangle([0, 0, box_w - 1, box_h - 1], 24, fill=MARKER if i == 0 else WHITE)
        lines = wrap(bd, steps[i], f, box_w - 24)[:2]
        ty = (box_h - len(lines) * 40) / 2
        for ln in lines:
            bd.text(((box_w - bd.textlength(ln, font=f)) / 2, ty), ln, font=f, fill=INK_SOLID)
            ty += 40
        c.sprites.append(Sprite(box, int(x - box_w / 2), int(y - box_h / 2), at, "pop", 0.3))
        c.events.append((at, "tick"))
        # curved arrow to next
        a0 = -math.pi / 2 + i * 2 * math.pi / n
        a1 = -math.pi / 2 + (i + 1) * 2 * math.pi / n
        size = 2 * R + 120
        im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        pad = 0.30 if n <= 4 else 0.38
        pts_arc = [(size / 2 + R * math.cos(a0 + (a1 - a0) * (pad + (1 - 2 * pad) * j / 14)),
                    size / 2 + R * math.sin(a0 + (a1 - a0) * (pad + (1 - 2 * pad) * j / 14))) for j in range(15)]
        d.line(pts_arc, fill=TEAL, width=9, joint="curve")
        _arrow(d, pts_arc[-3], pts_arc[-1], TEAL, 9, 30)
        c.sprites.append(Sprite(im, int(cx - size / 2), int(cy - size / 2), at + 0.2, "fade", 0.4))
    return c


# ---------------------------------------------------------------- compare
def build_compare(o, dur, zone=(1000, 600), W=980):
    L, R = o["left"], o["right"]
    colw, head_h, row_h = 420, 86, 64
    rows = max(len(L["items"]), len(R["items"]), 1)
    Hp = (70 if o.get("title") else 20) + head_h + rows * row_h + 80
    panel, _, p = _panel(W, Hp, accent=False)
    c = Card(panel, p)
    c.events.append((0.0, "whoosh"))
    y0 = _head(c, p, W, o.get("title"), 24, 46)
    ft, fi = font("bold", 40), font("regular", 34)
    d = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    for side, (col, x, fill, at) in enumerate([(L, p + 40, TEAL, 0.3), (R, p + W - 40 - colw, MARKER, 0.7)]):
        hd = Image.new("RGBA", (colw, head_h), (0, 0, 0, 0))
        hdd = ImageDraw.Draw(hd)
        hdd.rounded_rectangle([0, 0, colw - 1, head_h - 1], 22, fill=fill)
        t = wrap(hdd, col["title"], ft, colw - 30)[0]
        hdd.text(((colw - hdd.textlength(t, font=ft)) / 2, 20), t, font=ft, fill=WHITE if side == 0 else INK_SOLID)
        c.sprites.append(Sprite(hd, x, p + y0 + 6, at, "pop", 0.3))
        c.events.append((at, "tick"))
        for i, it in enumerate(col["items"]):
            ln = wrap(d, it, fi, colw - 30)[0]
            spr = _text_sprite(ln, fi, WHITE)
            c.sprites.append(Sprite(spr, x + 16, p + y0 + head_h + 26 + i * row_h, at + 0.25 + i * 0.2, "slide", 0.25))
    vs = Image.new("RGBA", (96, 96), (0, 0, 0, 0))
    vd = ImageDraw.Draw(vs)
    vd.ellipse([2, 2, 93, 93], fill=WHITE, outline=INK_SOLID, width=6)
    fv = font("bold", 38)
    vd.text((48 - vd.textlength("VS", font=fv) / 2, 26), "VS", font=fv, fill=INK_SOLID)
    c.sprites.append(Sprite(vs, p + W // 2 - 48, p + y0 + 6 - 4, 0.55, "pop", 0.3))
    return c


# ---------------------------------------------------------------- chart
def build_chart(o, dur, zone=(1000, 650), W=940):
    labels, vals = o["labels"], o["values"]
    n = len(labels)
    H_plot = int(max(260, min(430, zone[1] - 220)))
    Hp = (70 if o.get("title") else 20) + H_plot + 130
    panel, _, p = _panel(W, Hp, accent=False)
    c = Card(panel, p)
    c.events.append((0.0, "whoosh"))
    y0 = _head(c, p, W, o.get("title"), 24, 46)
    base_y = p + y0 + H_plot + 20
    x0, x1 = p + 70, p + W - 50
    axis = Image.new("RGBA", (x1 - x0 + 20, 10), (0, 0, 0, 0))
    ImageDraw.Draw(axis).rounded_rectangle([0, 0, x1 - x0 + 19, 8], 4, fill=WHITE)
    c.sprites.append(Sprite(axis, x0 - 10, base_y, 0.15, "wipe", 0.4, "x"))
    vmax = max(vals) or 1
    slot = (x1 - x0) / n
    bw = int(min(150, slot * 0.62))
    fv, fl = font("bold", 38), font("bold", 28)
    if o.get("kind") == "line":
        pts = [(x0 + slot * (i + .5), base_y - 14 - (v / vmax) * (H_plot - 50)) for i, v in enumerate(vals)]
        im = Image.new("RGBA", (W, Hp), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.line(pts, fill=MARKER, width=10, joint="curve")
        for x, y in pts:
            d.ellipse([x - 13, y - 13, x + 13, y + 13], fill=WHITE, outline=INK_SOLID, width=5)
        c.sprites.append(Sprite(im, 0, 0, 0.4, "wipe", max(0.6, dur * 0.4), "x"))
        for i, (x, y) in enumerate(pts):
            tv = f"{vals[i]:g}{o.get('unit', '')}"
            sp = _text_sprite(tv, fv, WHITE)
            c.sprites.append(Sprite(sp, int(x - sp.width / 2), int(y - 62), 0.5 + i * max(0.15, dur * 0.4 / n), "fade", 0.2))
    else:
        for i, v in enumerate(vals):
            at = 0.4 + i * max(0.25, min(0.7, (dur * 0.6) / n))
            h = max(16, int((v / vmax) * (H_plot - 50)))
            bar = Image.new("RGBA", (bw, h), (0, 0, 0, 0))
            ImageDraw.Draw(bar).rounded_rectangle([0, 0, bw - 1, h + 20], 16, fill=MARKER if v == vmax else TEAL)
            bx = int(x0 + slot * i + (slot - bw) / 2)
            c.sprites.append(Sprite(bar, bx, int(base_y - h), at, "growy", 0.5))
            tv = _text_sprite(f"{v:g}{o.get('unit', '')}", fv, WHITE)
            c.sprites.append(Sprite(tv, int(bx + (bw - tv.width) / 2), int(base_y - h - 56), at + 0.35, "fade", 0.2))
            c.events.append((at, "tick"))
    for i, lab in enumerate(labels):
        sp = _text_sprite(lab, fl, SOFT)
        c.sprites.append(Sprite(sp, int(x0 + slot * i + (slot - sp.width) / 2), base_y + 18, 0.3 + i * 0.08, "fade", 0.2))
    return c


# ---------------------------------------------------------------- plot
def build_plot(o, dur, zone=(1000, 650), W=940):
    kind = o.get("kind", "scatter")
    H_plot = int(max(300, min(480, zone[1] - 190)))
    Hp = (70 if o.get("title") else 20) + H_plot + 110
    panel, _, p = _panel(W, Hp, accent=False)
    c = Card(panel, p)
    c.events.append((0.0, "whoosh"))
    y0 = _head(c, p, W, o.get("title"), 24, 46)
    ax0, ax1 = p + 90, p + W - 50
    ay0, ay1 = p + y0 + 10, p + y0 + 10 + H_plot
    sx, sy = ax1 - ax0 - 30, ay1 - ay0 - 30
    ax = Image.new("RGBA", (W, Hp), (0, 0, 0, 0))
    d = ImageDraw.Draw(ax)
    d.line([ax0, ay0, ax0, ay1], fill=WHITE, width=7)
    d.line([ax0, ay1, ax1, ay1], fill=WHITE, width=7)
    fl = font("bold", 28)
    if o.get("x_label"):
        d.text(((ax0 + ax1) / 2 - _measure(o["x_label"], fl) / 2, ay1 + 14), o["x_label"], font=fl, fill=SOFT)
    if o.get("y_label"):
        yl = _text_sprite(o["y_label"], fl, SOFT).rotate(90, expand=True)
        ax.alpha_composite(yl, (p + 30, int((ay0 + ay1) / 2 - yl.height / 2)))
    c.sprites.append(Sprite(ax, 0, 0, 0.1, "fade", 0.3))
    rng = np.random.default_rng(7)

    def P(u, v):          # normalized (0-1) -> pixel
        return ax0 + 15 + u * sx, ay1 - 15 - v * sy

    def dots(points, colors, r=11):
        im = Image.new("RGBA", (W, Hp), (0, 0, 0, 0))
        dd = ImageDraw.Draw(im)
        for (u, v), col in zip(points, colors):
            x, y = P(u, v)
            dd.ellipse([x - r, y - r, x + r, y + r], fill=col, outline=INK_SOLID, width=3)
        return im

    t_pts = 0.35
    if kind == "regression":
        u = np.sort(rng.uniform(0.04, 0.96, 26))
        v = np.clip(0.12 + 0.72 * u + rng.normal(0, 0.07, 26), 0.03, 0.97)
        c.sprites.append(Sprite(dots(zip(u, v), [MARKER] * 26), 0, 0, t_pts, "wipe", min(1.2, dur * 0.3), "x"))
        m, b = np.polyfit(u, v, 1)
        line = Image.new("RGBA", (W, Hp), (0, 0, 0, 0))
        ImageDraw.Draw(line).line([P(0.02, m * 0.02 + b), P(0.98, m * 0.98 + b)], fill=TEAL, width=10)
        c.sprites.append(Sprite(line, 0, 0, t_pts + min(1.2, dur * 0.3) + 0.2, "wipe", 0.7, "x"))
    elif kind == "clusters":
        cols, pts, cc = [(255, 210, 63, 255), TEAL, (214, 69, 69, 255)], [], []
        cen = [(0.25, 0.7), (0.7, 0.75), (0.5, 0.22)]
        for (cu, cv), col in zip(cen, cols):
            for _ in range(11):
                pts.append((np.clip(rng.normal(cu, 0.07), .03, .97), np.clip(rng.normal(cv, 0.07), .03, .97)))
                cc.append(col)
        c.sprites.append(Sprite(dots(pts, [WHITE] * len(pts)), 0, 0, t_pts, "fade", 0.4))
        c.sprites.append(Sprite(dots(pts, cc), 0, 0, t_pts + 0.9, "fade", 0.6))
        cm = Image.new("RGBA", (W, Hp), (0, 0, 0, 0))
        cd = ImageDraw.Draw(cm)
        for (cu, cv) in cen:
            x, y = P(cu, cv)
            cd.line([x - 16, y - 16, x + 16, y + 16], fill=INK_SOLID, width=9)
            cd.line([x - 16, y + 16, x + 16, y - 16], fill=INK_SOLID, width=9)
        c.sprites.append(Sprite(cm, 0, 0, t_pts + 1.7, "pop" if False else "fade", 0.4))
    elif kind == "boundary":
        a = [(np.clip(rng.normal(0.3, 0.09), .03, .97), np.clip(rng.normal(0.72, 0.1), .03, .97)) for _ in range(14)]
        b = [(np.clip(rng.normal(0.7, 0.09), .03, .97), np.clip(rng.normal(0.28, 0.1), .03, .97)) for _ in range(14)]
        c.sprites.append(Sprite(dots(a + b, [TEAL] * 14 + [(214, 69, 69, 255)] * 14), 0, 0, t_pts, "wipe", 1.0, "x"))
        line = Image.new("RGBA", (W, Hp), (0, 0, 0, 0))
        ImageDraw.Draw(line).line([P(0.12, 0.2), P(0.9, 0.92)], fill=MARKER, width=10)
        c.sprites.append(Sprite(line, 0, 0, t_pts + 1.3, "wipe", 0.7, "x"))
    elif kind == "overfit":
        u = np.sort(rng.uniform(0.05, 0.95, 14))
        v = np.clip(0.5 + 0.3 * np.sin(u * 5) + rng.normal(0, 0.06, 14), .05, .95)
        c.sprites.append(Sprite(dots(zip(u, v), [MARKER] * 14), 0, 0, t_pts, "fade", 0.5))
        xs = np.linspace(0.05, 0.95, 90)
        wig = np.clip(np.polyval(np.polyfit(u, v, 9), xs), 0.02, 0.98)
        smooth = np.clip(np.polyval(np.polyfit(u, v, 3), xs), 0.02, 0.98)
        for cols, ys, at in [((214, 69, 69, 255), wig, t_pts + 0.8), (TEAL, smooth, t_pts + 2.0)]:
            im = Image.new("RGBA", (W, Hp), (0, 0, 0, 0))
            ImageDraw.Draw(im).line([P(x, y) for x, y in zip(xs, ys)], fill=cols, width=9, joint="curve")
            c.sprites.append(Sprite(im, 0, 0, at, "wipe", 0.9, "x"))
    else:
        u, v = rng.uniform(0.05, 0.95, 30), rng.uniform(0.05, 0.95, 30)
        c.sprites.append(Sprite(dots(zip(u, v), [MARKER] * 30), 0, 0, t_pts, "wipe", min(1.4, dur * 0.4), "x"))
    c.events.append((t_pts, "tick"))
    return c


# ---------------------------------------------------------------- neural network
def build_network(o, dur, zone=(1000, 650), W=940):
    layers, labels = o["layers"], o.get("labels") or []
    H = int(max(330, min(520, zone[1] - 150)))
    Hp = (70 if o.get("title") else 20) + H + 90
    panel, _, p = _panel(W, Hp, accent=False)
    c = Card(panel, p)
    c.events.append((0.0, "whoosh"))
    y0 = _head(c, p, W, o.get("title"), 24, 46)
    L = len(layers)
    xs = [p + 110 + i * (W - 220) / (L - 1) for i in range(L)]
    r = 26
    nodes = []
    for i, cnt in enumerate(layers):
        top = p + y0 + 20 + (H - 80) * 0.0
        span = H - 90
        ys = [p + y0 + 30 + span * (j + 0.5) / cnt for j in range(cnt)]
        nodes.append([(xs[i], y) for y in ys])
    stag = max(0.35, min(0.8, (dur * 0.6) / L))
    cols = [TEAL, MARKER, (214, 69, 69, 255), TEAL, MARKER]
    for i in range(L):
        at = 0.3 + i * stag
        if i < L - 1:
            im = Image.new("RGBA", (W, Hp), (0, 0, 0, 0))
            d = ImageDraw.Draw(im)
            for a in nodes[i]:
                for b in nodes[i + 1]:
                    d.line([a, b], fill=(255, 255, 255, 120), width=3)
            c.sprites.append(Sprite(im, 0, 0, at + 0.2, "fade", 0.4))
        layer = Image.new("RGBA", (W, Hp), (0, 0, 0, 0))
        d = ImageDraw.Draw(layer)
        for (x, y) in nodes[i]:
            d.ellipse([x - r, y - r, x + r, y + r], fill=cols[i % len(cols)], outline=WHITE, width=5)
        c.sprites.append(Sprite(layer, 0, 0, at, "pop", 0.35))
        c.events.append((at, "tick"))
        if i < len(labels) and labels[i]:
            sp = _text_sprite(labels[i], font("bold", 30), SOFT)
            c.sprites.append(Sprite(sp, int(xs[i] - sp.width / 2), p + y0 + H - 40, at + 0.2, "fade", 0.2))
    return c


# ---------------------------------------------------------------- formula / definition / timeline / stat
def build_formula(o, dur, zone=(1000, 500), W=940):
    f = font("mono", 82)
    expr = o["expr"]
    while _measure(expr, f) > W - 120 and f.size > 40:
        f = font("mono", f.size - 6)
    note_h = 70 if o.get("note") else 0
    Hp = (80 if o.get("title") else 30) + f.size + 140 + note_h
    panel, _, p = _panel(W, Hp, accent=False)
    c = Card(panel, p)
    c.events.append((0.0, "whoosh"))
    y0 = _head(c, p, W, o.get("title"), 26, 46)
    box = Image.new("RGBA", (W - 80, f.size + 70), (0, 0, 0, 0))
    ImageDraw.Draw(box).rounded_rectangle([0, 0, W - 81, f.size + 69], 24, fill=(16, 20, 30, 255), outline=MARKER, width=5)
    c.sprites.append(Sprite(box, p + 40, p + y0 + 10, 0.2, "pop", 0.3))
    spr = _text_sprite(expr, f, MARKER)
    c.sprites.append(Sprite(spr, p + (W - spr.width) // 2, p + y0 + 10 + 30, 0.5, "wipe", max(0.5, min(1.4, dur * 0.35)), "x"))
    c.events.append((0.5, "tick"))
    if o.get("note"):
        sp = _text_sprite(o["note"], font("regular", 38), WHITE)
        c.sprites.append(Sprite(sp, p + (W - sp.width) // 2, p + y0 + f.size + 110, 1.3, "fade", 0.3))
    return c


def build_definition(o, dur, zone=(1000, 600), W=940):
    ft, fm, fe = font("bold", 66), font("regular", 44), font("regular", 36)
    d = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    term = wrap(d, o["term"], ft, W - 140)[:1]
    mean = wrap(d, o["meaning"], fm, W - 120)[:4]
    ex = wrap(d, "Example: " + o["example"], fe, W - 120)[:2] if o.get("example") else []
    Hp = 130 + len(mean) * 58 + (30 + len(ex) * 48 if ex else 0) + 50
    panel, _, p = _panel(W, Hp)
    c = Card(panel, p)
    c.events.append((0.0, "whoosh"))
    band = Image.new("RGBA", (W - 60, 96), (0, 0, 0, 0))
    ImageDraw.Draw(band).rounded_rectangle([0, 0, W - 61, 95], 22, fill=MARKER)
    c.sprites.append(Sprite(band, p + 42, p + 30, 0.15, "wipe", 0.35, "x"))
    c.sprites.append(Sprite(_text_sprite(term[0], ft, INK_SOLID), p + 70, p + 40, 0.4, "fade", 0.2))
    y = p + 150
    for i, ln in enumerate(mean):
        c.sprites.append(Sprite(_text_sprite(ln, fm, WHITE), p + 62, y, 0.7 + i * 0.18, "slide", 0.25))
        y += 58
    y += 26
    for i, ln in enumerate(ex):
        c.sprites.append(Sprite(_text_sprite(ln, fe, MARKER), p + 62, y, 1.4 + i * 0.18, "fade", 0.25))
        y += 48
    c.events.append((0.4, "tick"))
    return c


def build_timeline(o, dur, zone=(1000, 450), W=980):
    steps = o["steps"]
    n = len(steps)
    Hp = (70 if o.get("title") else 20) + 230
    panel, _, p = _panel(W, Hp, accent=False)
    c = Card(panel, p)
    c.events.append((0.0, "whoosh"))
    y0 = _head(c, p, W, o.get("title"), 24, 46)
    ly = p + y0 + 55
    x0, x1 = p + 90, p + W - 90
    line = Image.new("RGBA", (x1 - x0, 12), (0, 0, 0, 0))
    ImageDraw.Draw(line).rounded_rectangle([0, 0, x1 - x0 - 1, 11], 6, fill=WHITE)
    c.sprites.append(Sprite(line, x0, ly - 6, 0.2, "wipe", max(0.6, dur * 0.5), "x"))
    f = font("bold", 30)
    d = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    for i, st in enumerate(steps):
        x = x0 + (x1 - x0) * i / (n - 1) if n > 1 else (x0 + x1) / 2
        at = 0.35 + i * max(0.3, min(0.8, dur * 0.5 / n))
        dot = Image.new("RGBA", (50, 50), (0, 0, 0, 0))
        ImageDraw.Draw(dot).ellipse([3, 3, 46, 46], fill=MARKER if i == n - 1 else TEAL, outline=WHITE, width=6)
        c.sprites.append(Sprite(dot, int(x - 25), ly - 25, at, "pop", 0.3))
        lines = wrap(d, st, f, int((x1 - x0) / max(1, n - 1)) - 14 if n > 1 else 300)[:2]
        for j, ln in enumerate(lines):
            sp = _text_sprite(ln, f, WHITE)
            c.sprites.append(Sprite(sp, int(x - sp.width / 2), ly + 38 + j * 36, at + 0.15, "fade", 0.2))
        c.events.append((at, "tick"))
    return c


def build_stat(o, dur, zone=(1000, 500), W=900):
    big = font("bold", 190)
    val = o["value"]
    while _measure(val, big) > W - 100 and big.size > 80:
        big = font("bold", big.size - 10)
    Hp = big.size + 130 + (70 if o.get("label") else 0)
    panel, _, p = _panel(W, Hp)
    c = Card(panel, p)
    c.events.append((0.0, "impact"))
    spr = _text_sprite(val, big, MARKER, stroke=0)
    c.sprites.append(Sprite(spr, p + (W - spr.width) // 2, p + 30, 0.15, "slam", 0.3))
    if o.get("label"):
        sp = _text_sprite(o["label"], font("bold", 46), WHITE)
        c.sprites.append(Sprite(sp, p + (W - sp.width) // 2, p + 60 + big.size, 0.55, "fade", 0.3))
    return c


BUILDERS = {"flow": build_flow, "cycle": build_cycle, "compare": build_compare, "chart": build_chart,
            "plot": build_plot, "network": build_network, "formula": build_formula,
            "definition": build_definition, "timeline": build_timeline, "stat": build_stat}
