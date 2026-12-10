"""Romanizer Agent (Whisper ka Urdu-script text -> Roman Urdu captions)
   + Copywriter Agent (YouTube title/description/tags, Instagram caption/hashtags)."""
from ..llm import ask

ROMAN_SYS = """You are a caption editor. The speaker read (mostly) from a known Roman Urdu script while recording.
A speech recognizer produced rough segments (often in Urdu/Hindi script, with many mistakes).
For each segment, output what the speaker ACTUALLY said there, written in clean Roman Urdu exactly the way the
script spells it. Strongly prefer the script's wording and spelling: find the matching part of the script and copy it.
English technical words in normal English spelling (machine learning, dataset, model, training).
If the speaker clearly said something not in the script, write that in Roman Urdu. Never translate to English,
never merge or split segments, never add words that were not spoken."""

SPEECH_SYS = """You are a caption transcriber. A speech recognizer produced rough segments of Urdu speech
(often in Urdu/Hindi script, with mistakes). Write what the speaker ACTUALLY SAID in each segment as clean Roman Urdu
(Urdu in English letters, WhatsApp style spelling). English technical words in normal English spelling (machine learning,
dataset, model, training). Use the optional script ONLY to get the spelling of technical terms and names right; never copy
script sentences that were not said. Do not translate to English, do not merge or split segments, do not add words."""

SPEECH_PROMPT = """SPELLING HINTS (what the speaker may have planned to say; technical terms only):
{script}

RECOGNIZED SEGMENTS (index | start-end seconds | rough text):
{segs}

Return ONLY JSON: {{"lines": ["roman urdu for segment 0", "..."]}} with EXACTLY {n} lines in the same order."""

ROMAN_PROMPT = """SCRIPT (what the speaker read):
{script}

RECOGNIZED SEGMENTS (index | start-end seconds | rough text):
{segs}

Return ONLY JSON: {{"lines": ["clean roman urdu for segment 0", "..."]}} with EXACTLY {n} lines in the same order."""


def romanize(segments, reference_script: str, mode: str = "speech"):
    out = []
    batch = 30
    for i in range(0, len(segments), batch):
        part = segments[i:i + batch]
        rows = "\n".join(f"{j} | {s['start']:.1f}-{s['end']:.1f} | {s['text']}" for j, s in enumerate(part))
        lines = []
        for attempt in range(2):
            if mode == "script":
                data = ask(ROMAN_PROMPT.format(script=reference_script[:7000], segs=rows, n=len(part)),
                           system=ROMAN_SYS, json_mode=True)
            else:
                data = ask(SPEECH_PROMPT.format(script=reference_script[:4000], segs=rows, n=len(part)),
                           system=SPEECH_SYS, json_mode=True)
            lines = [str(x) for x in data.get("lines", [])]
            if len(lines) == len(part):
                break
        if len(lines) != len(part):
            lines = (lines + [s["text"] for s in part])[:len(part)]
        out.extend(lines)
    return out


COPY_SYS = """You are a social media strategist for an AI-education creator in Pakistan. You write honest,
curiosity-driven titles (no clickbait lies), searchable descriptions and relevant hashtags."""

COPY_PROMPT = """Series: {series} - Day {day_no}/{total}
Topic: {title}
Script: {script}
Creator handle: {handle}

Return ONLY JSON:
{{"youtube": {{"title": "<= 70 chars, Roman Urdu + English, ends with #Shorts",
              "description": "3-5 short lines: what you learn, series day info, CTA, 3-5 hashtags",
              "tags": ["10-15 tags, english + roman urdu"]}},
  "instagram": {{"caption": "hook line + 2-4 short lines value + CTA (save/follow) ",
                "hashtags": ["15-20 hashtags without spaces"]}},
  "thumbnail_text": "2-4 punchy words for cover",
  "first_comment": "a question to drive comments"}}"""


def write_copy(series_title, day, total, script_text, handle):
    return ask(COPY_PROMPT.format(series=series_title, day_no=day["day_no"], total=total,
                                  title=day["title"], script=script_text[:4000], handle=handle),
               system=COPY_SYS, json_mode=True, lite=True)
