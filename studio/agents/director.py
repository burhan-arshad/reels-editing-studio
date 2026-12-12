"""Edit Director + Graphic Designer (dono sirf video me boli gayi baat se kaam karte hain, script se nahi).

Director : spoken transcript parh ke 'beats' decide karta hai — kis second pe kya samjhaya ja raha hai aur kaisa visual
           (flow / cycle / compare / chart / plot / network / formula / definition / stat ...) uske liye sahi hai.
Designer : har beat ke liye us ke boly gaye alfaaz se diagram ka spec (nodes, labels, numbers) runtime pe banata hai.
Renderer (media/graphics.py) spec ko animated graphic me badalta hai."""
import json, re
from ..llm import ask, note

TYPES = {
    "keyword": "naya concept / sawal introduce ho raha hai",
    "big_word": "sab se ahem lafz jis pe zor diya (1-2 words, sirf wahi jo bola gaya)",
    "bullets": "2-4 cheezein ginwayi ja rahi hain",
    "flow": "process / pipeline / cause->effect / steps (2-6 boxes, arrows)",
    "cycle": "dohrane wala loop (train -> test -> improve -> train)",
    "compare": "A vs B (do cheezon ka farq)",
    "chart": "numbers ka muqabla (bar/line) — numbers WOHI jo bole gaye",
    "plot": "ML concept ka graph: regression line / scatter / clusters / classification boundary / overfitting",
    "network": "neural network (layers aur neurons)",
    "formula": "equation / formula bola gaya",
    "definition": "kisi term ki definition di ja rahi hai",
    "timeline": "waqt ke hisaab se stages",
    "stat": "ek bara number (e.g. 90%, 1000 images)",
    "code": "chhota code idea",
    "screen": "laptop screen recording (agar maujood ho)",
}

DIRECTOR_SYS = """You are a senior editor of viral educational reels. You design visuals ONLY from the words actually
spoken in the video (given as a timed transcript). Every visual must appear exactly when the speaker says what it shows.
Never invent facts, numbers or terms that were not spoken."""

DIRECTOR_PROMPT = """Video length {dur:.1f}s. Topic context: {ctx}. Laptop screen recording available: {screen}.
Timed spoken transcript (Roman Urdu):
{chunks}

Visual types you may use:
{types}

Make the beats. Rules:
- Screen content must change every 2-5 seconds, no overlaps, each beat 1.8-5.5s (big_word 0.7-1.4s, stat 1.5-3s).
- First beat: hook keyword from 0.0 to ~2.4s. Last 2.5s are reserved for the CTA (do not use).
- Pick the type that best SHOWS what is being said (e.g. a process -> flow, a loop -> cycle, "A vs B" -> compare, numbers -> chart/stat,
  ML idea -> plot, neural net -> network). Avoid repeating the same type back to back.
- 2-4 big_word beats on the strongest terms. 4-8 icon moments (t + english search words for an icon, e.g. "brain", "database").
- zooms: 2-5 punch-ins on strong emphasis, not while a graphic is visible.
- "said" = the exact spoken words (copy from transcript) that this beat illustrates.

Return ONLY JSON:
{{"beats": [{{"start": 0.0, "end": 2.4, "type": "keyword", "said": "..."}}],
  "zooms": [{{"t": 3.2, "dur": 0.9, "scale": 1.15}}],
  "icons": [{{"t": 5.1, "query": "robot", "label": "AI"}}]}}"""

DESIGNER_SYS = """You are a motion-graphics designer. For each beat you create the exact content of the graphic from the
spoken words. Text must be short (labels max 3 words, titles max 5 words) and use the speaker's own terms (Roman Urdu or English
as spoken). Numbers must be ones the speaker said. Do not add facts."""

DESIGNER_PROMPT = """Topic context: {ctx}
Beats (index | type | spoken words):
{beats}

Schemas per type:
keyword   {{"title","subtitle","icon"}}                      icon = 1-2 english words for an icon search (optional)
big_word  {{"title","subtitle"}}
bullets   {{"title","items":[2-4 short],"icon"}}
flow      {{"title","nodes":[{{"id":"a","label":"","icon":""}}],"edges":[["a","b","optional label"]]}}   2-6 nodes, edges can branch
cycle     {{"title","steps":[3-5 short labels]}}
compare   {{"title","left":{{"title","items":[<=3]}},"right":{{"title","items":[<=3]}}}}
chart     {{"title","kind":"bar|line","labels":[],"values":[numbers],"unit":""}}
plot      {{"title","kind":"regression|scatter|clusters|boundary|overfit","x_label","y_label"}}
network   {{"title","layers":[2-5 ints each 1-6],"labels":["Input","Hidden","Output"]}}
formula   {{"title","expr":"plain text e.g. y = m*x + c","note"}}
definition {{"term","meaning":"<=14 words","example":"<=10 words"}}
timeline  {{"title","steps":[3-5 short labels]}}
stat      {{"value":"90%","label":""}}
code      {{"title","code":"<=8 lines"}}
screen    {{}}

Return ONLY JSON: {{"specs": [{{"index": 0, ...fields for that beat's type...}}]}} one item per beat, same order."""

OK_TYPES = set(TYPES) | {"cta", "diagram"}
MIN_LEN = {"big_word": 0.6, "stat": 1.2}


def _chunks_text(chunks):
    return "\n".join(f"{c['start']:.1f}-{c['end']:.1f}: {c['text']}" for c in chunks)[:11000]


def direct(chunks, ctx, duration, screen_len=0.0, cta_title=""):
    types = "\n".join(f"- {k}: {v}" for k, v in TYPES.items() if k != "screen" or screen_len > 0)
    note("Director: boli gayi baat se beats ban rahe hain")
    plan = ask(DIRECTOR_PROMPT.format(dur=duration, ctx=ctx, screen="yes" if screen_len > 0 else "no",
                                      chunks=_chunks_text(chunks), types=types),
               system=DIRECTOR_SYS, json_mode=True, temperature=0.4)
    beats = _clean_beats(plan.get("beats", []), duration, screen_len)
    if not beats:
        raise ValueError("Director ne koi beat nahi diya")
    note(f"Designer: {len(beats)} graphics ke diagrams runtime pe ban rahe hain")
    specs = {}
    try:
        rows = "\n".join(f"{i} | {b['type']} | {b.get('said', '')[:220]}" for i, b in enumerate(beats))
        out = ask(DESIGNER_PROMPT.format(ctx=ctx, beats=rows), system=DESIGNER_SYS, json_mode=True, temperature=0.3)
        for sp in out.get("specs", []):
            try:
                specs[int(sp.get("index"))] = sp
            except (TypeError, ValueError):
                pass
    except Exception as e:
        note(f"Designer fail ({str(e)[:80]}), simple graphics use honge")
    transcript = " ".join(c["text"] for c in chunks)
    overlays = []
    for i, b in enumerate(beats):
        o = {**b, **validate_spec(b["type"], specs.get(i, {}), b.get("said", ""), transcript)}
        overlays.append(o)
    return finalize({"overlays": overlays, "zooms": plan.get("zooms", []), "icons": plan.get("icons", [])},
                    duration, screen_len, cta_title)


def _clean_beats(raw, duration, screen_len):
    out = []
    for b in raw:
        try:
            t = str(b.get("type", "keyword"))
            t = "flow" if t == "diagram" else t
            if t not in OK_TYPES or t == "cta" or (t == "screen" and screen_len <= 0):
                t = "keyword"
            out.append({"start": float(b["start"]), "end": float(b["end"]), "type": t, "said": str(b.get("said", ""))})
        except (KeyError, TypeError, ValueError):
            continue
    return out


# ---------------- spec validation (runtime diagrams ka safety net) ----------------
def _s(x, n=40):
    return re.sub(r"\s+", " ", str(x or "")).strip()[:n]


def _list(x, n, k):
    return [_s(i, n) for i in (x if isinstance(x, list) else []) if _s(i, n)][:k]


def _num_ok(value, transcript):
    digits = re.findall(r"\d+(?:\.\d+)?", str(value))
    return all(d in transcript for d in digits)


def validate_spec(t, sp, said, transcript=""):
    """Spec ko saaf karo; kharab ho to keyword card jo bole gaye words se banta hai."""
    fb = {"type": "keyword", "title": _s(" ".join(said.split()[:5]) or "Dekhiye", 36), "subtitle": ""}
    try:
        if t == "keyword":
            return {"title": _s(sp.get("title") or fb["title"], 36), "subtitle": _s(sp.get("subtitle"), 44),
                    "icon": _s(sp.get("icon"), 24)}
        if t == "big_word":
            return {"title": _s(sp.get("title") or fb["title"], 20), "subtitle": _s(sp.get("subtitle"), 24)}
        if t == "bullets":
            items = _list(sp.get("items"), 44, 4)
            return {"title": _s(sp.get("title"), 36), "items": items, "icon": _s(sp.get("icon"), 24)} if len(items) >= 2 else fb
        if t == "flow":
            nodes = [{"id": _s(n.get("id") or i, 8), "label": _s(n.get("label"), 22), "icon": _s(n.get("icon"), 24)}
                     for i, n in enumerate(sp.get("nodes") or []) if isinstance(n, dict) and _s(n.get("label"))][:6]
            ids = {n["id"] for n in nodes}
            edges = [[_s(e[0], 8), _s(e[1], 8), _s(e[2], 16) if len(e) > 2 else ""] for e in (sp.get("edges") or [])
                     if isinstance(e, list) and len(e) >= 2 and _s(e[0], 8) in ids and _s(e[1], 8) in ids and e[0] != e[1]]
            if len(nodes) < 2:
                return fb
            if not edges:
                edges = [[nodes[i]["id"], nodes[i + 1]["id"], ""] for i in range(len(nodes) - 1)]
            return {"title": _s(sp.get("title"), 36), "nodes": nodes, "edges": edges[:10]}
        if t in ("cycle", "timeline"):
            steps = _list(sp.get("steps"), 22, 5)
            return {"title": _s(sp.get("title"), 36), "steps": steps} if len(steps) >= 3 else (
                {"title": _s(sp.get("title"), 36), "steps": steps} if t == "timeline" and len(steps) >= 2 else fb)
        if t == "compare":
            L, R = sp.get("left") or {}, sp.get("right") or {}
            if not (_s(L.get("title")) and _s(R.get("title"))):
                return fb
            return {"title": _s(sp.get("title"), 36), "left": {"title": _s(L.get("title"), 22), "items": _list(L.get("items"), 30, 3)},
                    "right": {"title": _s(R.get("title"), 22), "items": _list(R.get("items"), 30, 3)}}
        if t == "chart":
            labels = _list(sp.get("labels"), 14, 6)
            vals = []
            for v in sp.get("values") or []:
                try:
                    vals.append(float(v))
                except (TypeError, ValueError):
                    pass
            if len(labels) < 2 or len(vals) != len(labels) or not all(_num_ok(f"{v:g}", transcript) for v in vals):
                return fb
            return {"title": _s(sp.get("title"), 36), "kind": "line" if sp.get("kind") == "line" else "bar",
                    "labels": labels, "values": vals, "unit": _s(sp.get("unit"), 6)}
        if t == "plot":
            kind = sp.get("kind") if sp.get("kind") in ("regression", "scatter", "clusters", "boundary", "overfit") else "scatter"
            return {"title": _s(sp.get("title"), 36), "kind": kind, "x_label": _s(sp.get("x_label"), 16),
                    "y_label": _s(sp.get("y_label"), 16)}
        if t == "network":
            layers = [max(1, min(6, int(x))) for x in (sp.get("layers") or []) if str(x).isdigit() or isinstance(x, int)][:5]
            if len(layers) < 2:
                layers = [3, 4, 2]
            return {"title": _s(sp.get("title"), 36), "layers": layers, "labels": _list(sp.get("labels"), 12, 5)}
        if t == "formula":
            expr = _s(sp.get("expr"), 40)
            return {"title": _s(sp.get("title"), 30), "expr": expr, "note": _s(sp.get("note"), 40)} if expr else fb
        if t == "definition":
            term, meaning = _s(sp.get("term"), 28), _s(sp.get("meaning"), 110)
            return {"term": term, "meaning": meaning, "example": _s(sp.get("example"), 70)} if term and meaning else fb
        if t == "stat":
            val = _s(sp.get("value"), 12)
            return {"value": val, "label": _s(sp.get("label"), 34)} if val and _num_ok(val, transcript) else fb
        if t == "code":
            code = "\n".join(str(sp.get("code", "")).replace("\t", "    ").splitlines()[:8])
            return {"title": _s(sp.get("title") or "python", 24), "code": code} if code.strip() else fb
        if t == "screen":
            return {"screen_from": 0}
    except Exception:
        pass
    return fb


# ---------------- timing sanitize ----------------
def finalize(plan, duration, screen_len, cta_title):
    out, last_end = [], 0.0
    for o in sorted(plan.get("overlays", []), key=lambda x: float(x.get("start", 0))):
        t = o.get("type")
        s_, e_ = max(float(o.get("start", 0)), last_end), min(float(o.get("end", 0)), duration)
        if t == "big_word":
            e_ = min(e_, s_ + 1.4)
        if t == "stat":
            e_ = min(e_, s_ + 3.0)
        if e_ - s_ < MIN_LEN.get(t, 1.0):
            continue
        if t == "screen":
            frm = max(0.0, float(o.get("screen_from", 0)))
            e_ = min(e_, s_ + max(0.5, screen_len - frm))
            o["screen_from"] = frm
        o["start"], o["end"] = round(s_, 2), round(e_, 2)
        out.append(o)
        last_end = e_ + 0.15
    if duration > 8:
        s_ = duration - 2.5
        kept = []
        for o in out:
            if o["end"] > s_ - 0.2:
                o["end"] = round(s_ - 0.2, 2)
            if o["end"] - o["start"] >= MIN_LEN.get(o["type"], 1.0):
                kept.append(o)
        out = kept + [{"start": round(s_, 2), "end": round(duration, 2), "type": "cta",
                       "title": cta_title or "Next part kal!", "subtitle": "Follow karo"}]
    bigs = [(o["start"], o["end"]) for o in out if o["type"] == "big_word"]
    gfx = [(o["start"], o["end"]) for o in out if o["type"] != "big_word"]
    zooms = []
    for z in plan.get("zooms", []):
        try:
            t = float(z.get("t", 0))
            d = min(max(float(z.get("dur", 0.8)), 0.4), 2.0)
            sc = min(max(float(z.get("scale", 1.15)), 1.06), 1.2)
        except (TypeError, ValueError):
            continue
        if 0.3 < t < duration - 1 and not any(a - 0.2 < t < b for a, b in gfx):
            zooms.append({"t": round(t, 2), "dur": d, "scale": sc})
    icons, last = [], -10.0
    for ic in sorted(plan.get("icons", []), key=lambda x: float(x.get("t", 0) or 0)):
        try:
            t = float(ic.get("t", 0))
        except (TypeError, ValueError):
            continue
        q = _s(ic.get("query") or ic.get("icon") or ic.get("emoji"), 30)
        if not q or t < 0.5 or t > duration - 1.6 or t - last < 1.8 or any(a - 0.3 < t < b + 0.2 for a, b in bigs):
            continue
        icons.append({"type": "icon", "start": round(t, 2), "end": round(t + 1.4, 2), "icon": q,
                      "label": _s(ic.get("label"), 12)})
        last = t
    return {"overlays": out, "zooms": zooms[:6], "icons": icons[:8]}


# ---------------- AI band ho to ----------------
def fallback_plan(chunks, duration, screen_len=0.0, cta_title=""):
    """AI na chale: transcript ko barabar hisson me baant ke bole gaye words ke keyword/bullets cards."""
    text_chunks = [c for c in chunks if c.get("text")]
    overlays = [{"start": 0.0, "end": 2.4, "type": "keyword",
                 "title": _s(" ".join(text_chunks[0]["text"].split()[:5]) if text_chunks else "Dekhiye", 36), "subtitle": ""}]
    a, b = 3.0, max(3.5, duration - 3.2)
    n = max(1, int((b - a) // 4.5))
    step = (b - a) / n
    for i in range(n):
        s0 = a + i * step
        words = " ".join(c["text"] for c in text_chunks if s0 <= c["start"] < s0 + step).split()
        if len(words) < 3:
            continue
        overlays.append({"start": round(s0, 2), "end": round(min(s0 + 3.4, b), 2), "type": "keyword",
                         "title": _s(" ".join(words[:5]), 36), "subtitle": _s(" ".join(words[5:10]), 44)})
    return finalize({"overlays": overlays, "zooms": [], "icons": []}, duration, screen_len, cta_title)
