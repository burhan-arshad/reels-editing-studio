"""Groq Whisper (free tier): whisper-large-v3 se word-level timestamps ke sath transcription.
Free limits: 20 req/min, 7200 audio sec/hour, 25 MB file. Local CPU pe kuch load nahi."""
import subprocess, tempfile, time
from pathlib import Path
import httpx
from ..config import settings
from ..llm import note

URL = "https://api.groq.com/openai/v1/audio/transcriptions"


def available() -> bool:
    return bool(settings().get("groq_api_key"))


def _compress(wav: Path) -> Path:
    """16 kHz mono FLAC (loss-less, chhota) — 25MB limit se bachne ke liye."""
    out = Path(tempfile.gettempdir()) / f"asr_{wav.stem}_{int(time.time())}.flac"
    subprocess.run([settings()["ffmpeg_path"], "-y", "-loglevel", "error", "-i", str(wav), "-ac", "1", "-ar", "16000",
                    "-c:a", "flac", str(out)], check=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return out


def transcribe(wav: Path, language="ur", prompt="") -> list:
    """Returns segments: [{start,end,text,words:[{w,start,end}]}] (local whisper jaisa same format)."""
    s = settings()
    f = _compress(wav)
    try:
        data = None
        for attempt in range(4):
            with open(f, "rb") as fh:
                r = httpx.post(URL, headers={"Authorization": f"Bearer {s['groq_api_key']}"},
                               files={"file": (f.name, fh, "audio/flac")},
                               data={"model": s["groq_asr_model"], "response_format": "verbose_json",
                                     "timestamp_granularities[]": ["word", "segment"], "language": language,
                                     "temperature": "0", **({"prompt": prompt[:800]} if prompt else {})},
                               timeout=300)
            if r.status_code == 429:
                wait = float(r.headers.get("retry-after", 20 * (attempt + 1)))
                note(f"Groq ASR rate limit, {wait:.0f}s ruk raha hoon")
                time.sleep(min(wait, 90))
                continue
            if r.status_code in (401, 403):
                raise RuntimeError("Groq key galat hai (ASR)")
            if r.status_code >= 400:
                raise RuntimeError(f"Groq ASR {r.status_code}: {r.text[:200]}")
            data = r.json()
            break
        if data is None:
            raise RuntimeError("Groq ASR rate limit se nikal nahi paya")
    finally:
        f.unlink(missing_ok=True)
    words = [{"w": str(w["word"]).strip(), "start": float(w["start"]), "end": float(w["end"])}
             for w in data.get("words", []) if str(w.get("word", "")).strip()]
    segs = []
    for sg in data.get("segments", []):
        a, b = float(sg["start"]), float(sg["end"])
        ws = [w for w in words if a - 0.02 <= w["start"] < b + 0.02]
        if ws:
            segs.append({"start": a, "end": b, "text": str(sg.get("text", "")).strip(), "words": ws})
    if not segs and words:       # segments na ayen to words se bana lo
        for i in range(0, len(words), 12):
            ws = words[i:i + 12]
            segs.append({"start": ws[0]["start"], "end": ws[-1]["end"], "text": " ".join(x["w"] for x in ws), "words": ws})
    return segs
