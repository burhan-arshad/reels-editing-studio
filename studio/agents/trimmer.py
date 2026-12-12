"""Trim Agent: jahan tum bol nahi rahe wo hissa kaat deta hai.
1) Silero VAD (faster-whisper ke sath aata hai, offline, noise me bhi theek) se asli speech ke hisse
2) Lambi pauses (trim_min_pause se zyada) hata di jati hain, har bol ke aage peeche thora pad
3) Retake agent (AI): galat start / dohraya hua jumla / recording ki baat-cheet pakad ke hata deta hai
Output: keep intervals + report (trim.json) — UI/log me dikhta hai kitna kata."""
import json
from pathlib import Path
from ..config import settings
from ..llm import ask, note

PAD_BEFORE, PAD_AFTER = 0.08, 0.14


def speech_regions(wav: Path, duration: float):
    """VAD se [(start,end)] seconds. VAD fail ho to energy-based fallback."""
    s = settings()
    min_pause = float(s["trim_min_pause"])
    try:
        import subprocess
        import numpy as np
        from faster_whisper.vad import VadOptions, get_speech_timestamps
        raw = subprocess.run([s["ffmpeg_path"], "-loglevel", "error", "-i", str(wav), "-ac", "1", "-ar", "16000",
                              "-f", "f32le", "-"], capture_output=True, check=True,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
        audio = np.frombuffer(raw, dtype=np.float32)
        opts = VadOptions(threshold=0.42, min_speech_duration_ms=120,
                          min_silence_duration_ms=int(min_pause * 1000), speech_pad_ms=60)
        ts = get_speech_timestamps(audio, opts, sampling_rate=16000)
        regions = [(t["start"] / 16000, t["end"] / 16000) for t in ts]
        if regions:
            return regions, "silero-vad"
    except Exception as e:
        note(f"Trim: VAD nahi chala ({str(e)[:80]}), energy method")
    from ..media import speech
    return speech.silence_intervals(wav, duration, min_pause), "energy"


def merge(regions, duration, min_pause):
    """Pad lagao, chhoti gaps (<= min_pause) jodo."""
    out = []
    for a, b in sorted(regions):
        a, b = max(0.0, a - PAD_BEFORE), min(duration, b + PAD_AFTER)
        if out and a - out[-1][1] <= min_pause:
            out[-1] = (out[-1][0], max(out[-1][1], b))
        elif b - a > 0.12:
            out.append((a, b))
    return out


RETAKE_SYS = """You are a video editor's assistant for talking-head recordings. You see a timed transcript (Roman Urdu).
Find segments that must be CUT: (1) false starts / abandoned sentences, (2) the same sentence said again later
(a retake) - cut the EARLIER weaker attempt, keep the last complete one, (3) talk to the recorder/camera
('ruko', 'dobara', 'cut', 'ek minute') or non-content chatter. Be conservative: when unsure, keep it.
Never cut the only occurrence of an idea."""

RETAKE_PROMPT = """Segments (index | start-end | text):
{rows}

Return ONLY JSON: {{"cut": [{{"index": 3, "reason": "retake of segment 5"}}]}} (empty list if nothing to cut)."""


def find_retakes(segments):
    if len(segments) < 3:
        return []
    rows = "\n".join(f"{i} | {s['start']:.1f}-{s['end']:.1f} | {s.get('roman') or s['text']}"
                     for i, s in enumerate(segments))
    try:
        data = ask(RETAKE_PROMPT.format(rows=rows[:9000]), system=RETAKE_SYS, json_mode=True, lite=True,
                   temperature=0.1, budget=60)
    except Exception as e:
        note(f"Trim: retake detection skip ({str(e)[:80]})")
        return []
    cuts = []
    for c in data.get("cut", []):
        try:
            i = int(c.get("index"))
        except (TypeError, ValueError):
            continue
        # aakhri segment kabhi nahi katte; 8s se lambe segment ko bhi nahi (galti ka khatra)
        if 0 <= i < len(segments) - 1 and segments[i]["end"] - segments[i]["start"] < 8:
            cuts.append({"index": i, "start": segments[i]["start"], "end": segments[i]["end"],
                         "reason": str(c.get("reason", ""))[:80]})
    if len(cuts) > max(1, len(segments) // 3):      # itna zyada = AI ghalat, ignore
        note("Trim: AI ne bohat zyada segments katne ko kaha, ignore kiya")
        return []
    return cuts


def subtract(intervals, cuts):
    out = []
    for a, b in intervals:
        pieces = [(a, b)]
        for c in cuts:
            nxt = []
            for x, y in pieces:
                if c["end"] <= x or c["start"] >= y:
                    nxt.append((x, y))
                    continue
                if c["start"] > x:
                    nxt.append((x, c["start"]))
                if c["end"] < y:
                    nxt.append((c["end"], y))
            pieces = nxt
        out += [(x, y) for x, y in pieces if y - x > 0.12]
    return out


def plan(wav: Path, duration: float, segments, work: Path):
    s = settings()
    min_pause = float(s["trim_min_pause"])
    regions, method = speech_regions(wav, duration)
    keep = merge(regions, duration, min_pause)
    cuts = find_retakes(segments) if s.get("remove_retakes", True) else []
    if cuts:
        keep = subtract(keep, cuts)
    kept = sum(b - a for a, b in keep)
    if not keep or kept < duration * 0.2:          # safety: poori video na kate
        note("Trim: bohat kam bacha, safe mode me poori video rakh raha hoon")
        keep, cuts, method = [(0.0, duration)], [], "safe-fallback"
        kept = duration
    report = {"method": method, "original": round(duration, 2), "kept": round(kept, 2),
              "removed": round(duration - kept, 2), "pieces": len(keep), "retakes_cut": cuts,
              "keep": [[round(a, 3), round(b, 3)] for a, b in keep]}
    (work / "trim.json").write_text(json.dumps(report, indent=1, ensure_ascii=False), encoding="utf-8")
    note(f"Trim: {duration:.1f}s -> {kept:.1f}s ({len(keep)} pieces, {method}, {len(cuts)} retakes)")
    return [(round(a, 3), round(b, 3)) for a, b in keep], report
