"""Edit Director Agent: final timeline transcript + script visuals -> overlay/zoom plan (JSON).
Renderer is plan ko deterministic tareeqe se execute karta hai (LLM sirf decide karta hai, render nahi)."""
from ..llm import ask

SYSTEM = """You are a top short-form video editor for educational reels. You decide WHEN visuals appear so they
match exactly what the speaker is saying. You never invent facts: overlay text must come from the script/transcript."""

PROMPT = """Video duration: {dur:.1f}s. Has laptop screen recording: {has_screen} (length {screen_len:.1f}s).
Transcript chunks on the final timeline (start-end: text):
{chunks}

Script sections with planned visuals (JSON):
{sections}

Make the edit plan. Rules:
- Edit like a top viral educational reel: the screen must change every 2-5 seconds. No overlaps.
- First overlay = hook keyword card from 0.0s to ~2.5s.
- Types and when to use them:
  keyword  (1.8-3.5s): a concept name or question being introduced.
  bullets  (2.5-5s): speaker lists 2-4 things; items appear one by one so time it while they are listed.
  diagram  (3-6s): a process / flow / cause->effect (3-5 short boxes in order); boxes pop in one by one.
  code     (2.5-5s): only when a tiny code idea is being explained.
  big_word (0.7-1.4s): ONE key term slammed on screen with impact sound + flash + shake, exactly when the
            speaker says the most important word (2-4 per video, e.g. "OVERFITTING", "DATA", "90%").
            title = the word (max 2 words), optional subtitle (max 3 words Roman Urdu).
  screen   : laptop screen recording (only if it exists), during the demo part, needs "screen_from".
- Aim for roughly: 1 hook, 2-4 big_word, 2-4 cards/diagrams/bullets, plus screen if available.
- Keep text short (max ~5 words per line, max 4 items). Text must match what is said.
- Graphics are placed automatically in a safe zone that never covers the face, so do not describe positions.
- icons: 4-8 emoji icons that pop beside the face for ~1.4s exactly when a concrete thing is mentioned
  (data 📊, robot/AI 🤖, brain 🧠, phone 📱, money 💰, chai ☕, cricket 🏏, warning ⚠️, idea 💡, check ✅, cross ❌,
  rocket 🚀, book 📚, laptop 💻, target 🎯). Not during big_word. label = 1-2 words Roman Urdu/English.
- zooms: 2-5 punch-ins on the strongest emphasis words only (t = start time, dur 0.6-1.5s, scale 1.12-1.18),
  never while a graphic is on screen (framing also changes automatically at every jump cut).
- Last 2.5s: cta card (title like "Day N+1: ...", subtitle "Follow karo").

Return ONLY JSON:
{{"overlays": [{{"start": 0.0, "end": 2.5, "type": "keyword|bullets|diagram|code|big_word|screen|cta",
                "title": "", "subtitle": "", "items": [], "code": "", "screen_from": 0}}],
  "zooms": [{{"t": 3.2, "dur": 0.9, "scale": 1.15}}],
  "icons": [{{"t": 5.1, "emoji": "🤖", "label": "AI"}}]}}"""


def direct(words_chunks, sections, duration, screen_len=0.0, cta_title=""):
    chunk_txt = "\n".join(f"{c['start']:.1f}-{c['end']:.1f}: {c['text']}" for c in words_chunks)
    plan = ask(PROMPT.format(dur=duration, has_screen=screen_len > 0, screen_len=screen_len,
                             chunks=chunk_txt[:12000], sections=sections),
               system=SYSTEM, json_mode=True)
    return sanitize(plan, duration, screen_len, cta_title)


def sanitize(plan, duration, screen_len, cta_title):
    """LLM ke times ko clamp karo, overlaps hatao, invalid types drop."""
    ok_types = {"keyword", "bullets", "diagram", "code", "screen", "cta", "big_word"}
    out, last_end = [], 0.0
    for o in sorted(plan.get("overlays", []), key=lambda x: float(x.get("start", 0))):
        t = o.get("type")
        if t not in ok_types or (t == "screen" and screen_len <= 0):
            continue
        s, e = max(float(o.get("start", 0)), last_end), min(float(o.get("end", 0)), duration)
        if t == "big_word":
            e = min(e, s + 1.4)
        if e - s < (0.6 if t == "big_word" else 1.0):
            continue
        if t == "screen":
            frm = max(0.0, float(o.get("screen_from", 0)))
            e = min(e, s + max(0.5, screen_len - frm))
            o["screen_from"] = frm
        o["start"], o["end"] = round(s, 2), round(e, 2)
        o["items"] = [str(i)[:40] for i in (o.get("items") or [])][:5]
        out.append(o)
        last_end = e + 0.15
    if duration > 8 and not any(o["type"] == "cta" for o in out):
        s = duration - 2.5
        kept = []
        for o in out:
            if o["end"] > s - 0.2:
                o["end"] = round(s - 0.2, 2)
            if o["end"] - o["start"] >= (0.6 if o["type"] == "big_word" else 1.0):
                kept.append(o)
        out = kept
        out.append({"start": round(s, 2), "end": round(duration, 2), "type": "cta",
                    "title": cta_title or "Next part kal!", "subtitle": "Follow karo", "items": []})
    screens = [(o["start"], o["end"]) for o in out if o["type"] == "screen"]
    zooms = []
    for z in plan.get("zooms", []):
        t = float(z.get("t", 0))
        d = min(max(float(z.get("dur", 0.8)), 0.4), 2.0)
        if 0.3 < t < duration - 1 and not any(a - 0.5 < t < b for a, b in screens):
            zooms.append({"t": round(t, 2), "dur": d, "scale": min(max(float(z.get("scale", 1.12)), 1.04), 1.2)})
    bigs = [(o["start"], o["end"]) for o in out if o["type"] == "big_word"]
    icons, last = [], -10.0
    for ic in sorted(plan.get("icons", []), key=lambda x: float(x.get("t", 0))):
        try:
            t = float(ic.get("t", 0))
        except (TypeError, ValueError):
            continue
        emoji = str(ic.get("emoji", "")).strip()[:4]
        if not emoji or t < 0.5 or t > duration - 1.6 or t - last < 1.8:
            continue
        if any(a - 0.3 < t < b + 0.2 for a, b in bigs):
            continue
        icons.append({"type": "icon", "start": round(t, 2), "end": round(t + 1.4, 2), "emoji": emoji,
                      "label": str(ic.get("label", ""))[:12]})
        last = t
    gfx = [(o["start"], o["end"]) for o in out if o["type"] != "big_word"]
    zooms = [z for z in zooms if not any(a - 0.2 < z["t"] < b for a, b in gfx)]
    return {"overlays": out, "zooms": zooms[:6], "icons": icons[:8]}
