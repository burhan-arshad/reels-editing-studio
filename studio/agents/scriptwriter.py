"""Script Writer Agent: day plan -> Roman Urdu reel script + teleprompter + recording guide."""
from ..llm import ask

SYSTEM = """You write viral, accurate educational reel scripts in Roman Urdu (Urdu written in English letters,
the way Pakistanis text on WhatsApp). Technical terms stay in English (model, dataset, training, neural network...).
Short spoken sentences, friendly 'aap' tone, zero fluff, never wrong facts. You think like a reel editor: every
6-8 seconds something new should appear on screen."""

PROMPT = """Series: {series} (Day {day_no} of {total})
Previous day: {prev}
Next day: {next}
Today's plan (JSON): {plan}

Write the script for a {dur}-second reel (~{words} spoken words).
Structure: hook (0-3s, curiosity/question, no "Assalam o Alaikum doston" style intro) -> concept -> real-life example ->
{demo_part} -> 1-line recap -> CTA ("Kal Day {next_no}: ..." + follow).
For each section give the exact lines to SAY and a visual for the editor. Visual types:
  keyword (title + optional subtitle), bullets (title + 2-4 short items), diagram (3-5 short boxes in flow order),
  code (<= 8 lines python), big_word (one key term slammed on screen), screen (laptop screen recording), none.

Return ONLY JSON:
{{"hook": "...",
  "sections": [{{"part": "hook|concept|example|demo|recap|cta", "say": "Roman Urdu lines",
                 "visual": {{"type": "keyword|bullets|diagram|code|big_word|screen|none", "title": "...",
                             "subtitle": "", "items": [], "code": ""}}}}],
  "teleprompter": "full script as plain text, one sentence per line",
  "demo_steps": ["step-by-step what to do on laptop while recording screen (empty list if no demo)"],
  "recording_tips": ["3-5 short tips for this specific video"],
  "estimated_sec": {dur}}}"""


def write_script(series_title: str, day: dict, total: int, prev_title: str = "", next_title: str = "") -> dict:
    plan = day["plan"]
    dur = int(plan.get("duration_sec") or 60)
    is_demo = day["mode"] == "explain+demo"
    demo_part = ("demo section: tell viewer what you are doing on laptop; editor will show screen recording"
                 if is_demo else "no laptop demo, use a second quick example or analogy instead")
    data = ask(PROMPT.format(series=series_title, day_no=day["day_no"], total=total,
                             prev=prev_title or "none (first day)", next=next_title or "series end",
                             next_no=day["day_no"] + 1, plan=plan, dur=dur, words=int(dur * 2.4),
                             demo_part=demo_part),
               system=SYSTEM, json_mode=True)
    if not data.get("teleprompter"):
        data["teleprompter"] = "\n".join(s.get("say", "") for s in data.get("sections", []))
    return data
