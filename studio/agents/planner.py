"""Curriculum Planner Agent (2 phase, taake din kabhi kam na hon):
Phase 1: poori series ka outline (har din ka sirf title) — count verify, kam ho to dobara.
Phase 2: 5-5 din ke batches me detail (goal, points, example, mode, demo, visuals)."""
from ..llm import ask, note

SYSTEM = """You are a senior AI/ML educator and curriculum designer for short-form video (Instagram Reels / YouTube Shorts).
Audience: Pakistani students & beginners who understand Roman Urdu. Every episode is self-contained but builds on
the previous one. You are strict about technical accuracy and you ALWAYS return exactly the number of items asked."""

OUTLINE = """Topic: {topic}
Level: {level}
Creator notes: {notes}

Create the outline of a reel series with EXACTLY {n} days. One small concept per day (45-90s reel),
progressive order (basics -> intuition -> practical). Day 1 = what it is and why it matters.
Return ONLY JSON: {{"series_title": "...", "days": ["Day 1 English title", "Day 2 ...", ... exactly {n} strings]}}"""

AUTO_N = """Topic: {topic}. Level: {level}. How many daily 60-second reels (between 20 and 30) does a beginner need to
understand this topic properly, one small concept per reel? Return ONLY JSON: {{"days": <number>}}"""

DETAIL = """Series: {series} on "{topic}" ({level}). Full outline:
{outline}

Now write details for days {a} to {b} ONLY (exactly {k} items). Rules:
- "mode" = "explain" when talking-head + graphics is enough; "explain+demo" ONLY when a tiny laptop demo
  (Colab / a library call / a tool) genuinely helps and fits in under 40 seconds of screen time.
- real_life_example: everyday Pakistani-life analogy (chai dhaba, cricket, rickshaw, bazaar, exams, WhatsApp...).
- visual_ideas: 2-4 simple visuals (diagram A->B->C, keyword, bullet list, tiny code, an emoji icon).
Return ONLY JSON: {{"days": [{{"day": {a}, "title": "...", "title_roman": "Roman Urdu title",
  "goal": "one line", "key_points": ["..."], "real_life_example": "...", "mode": "explain" | "explain+demo",
  "demo": "what to show on laptop, or empty", "visual_ideas": ["..."], "duration_sec": 60}}]}}"""


def _outline(topic, level, notes, n):
    for attempt in range(3):
        data = ask(OUTLINE.format(topic=topic, level=level, notes=notes or "none", n=n),
                   system=SYSTEM, json_mode=True)
        titles = [str(t).strip() for t in (data.get("days") or []) if str(t).strip()]
        titles = [t.split(":", 1)[1].strip() if t.lower().startswith("day") and ":" in t else t for t in titles]
        if len(titles) >= n:
            return data.get("series_title") or topic, titles[:n]
        note(f"Outline me {len(titles)}/{n} din aaye, dobara bana raha hoon...")
    if not titles:
        raise ValueError("Planner outline nahi bana saka")
    # phir bhi kam -> jo mile unko aage barhao
    extra = ask(f"Series on {topic}. Existing days: {titles}. Add {n - len(titles)} more next-day titles "
                f"continuing the progression. Return JSON {{\"days\": [..]}}", system=SYSTEM, json_mode=True)
    titles += [str(t) for t in extra.get("days", [])]
    return data.get("series_title") or topic, titles[:n]


def plan_series(topic: str, days: int = 0, level: str = "beginner", notes: str = "") -> dict:
    n = int(days or 0)
    if n <= 0:
        try:
            n = int(ask(AUTO_N.format(topic=topic, level=level), json_mode=True, lite=True).get("days", 24))
        except Exception:
            n = 24
        n = max(20, min(30, n))
    n = max(1, min(60, n))
    note(f"Planner: {n} din ka outline")
    series_title, titles = _outline(topic, level, notes, n)
    outline = "\n".join(f"Day {i}: {t}" for i, t in enumerate(titles, 1))
    out = []
    for a in range(1, n + 1, 5):
        b = min(n, a + 4)
        note(f"Planner: din {a}-{b} ki detail")
        got = {}
        for attempt in range(2):
            data = ask(DETAIL.format(series=series_title, topic=topic, level=level, outline=outline,
                                     a=a, b=b, k=b - a + 1), system=SYSTEM, json_mode=True)
            for d in data.get("days", []):
                try:
                    i = int(d.get("day"))
                except (TypeError, ValueError):
                    continue
                if a <= i <= b:
                    got[i] = d
            if len(got) == b - a + 1:
                break
        for i in range(a, b + 1):
            d = got.get(i) or {"title": titles[i - 1], "goal": "", "key_points": [], "mode": "explain"}
            d["day"] = i
            d["title"] = d.get("title") or titles[i - 1]
            d["mode"] = "explain+demo" if "demo" in str(d.get("mode", "")) else "explain"
            d.setdefault("demo", "")
            d.setdefault("duration_sec", 60)
            out.append(d)
    return {"series_title": series_title, "days": out}
