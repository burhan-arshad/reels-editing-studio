"""Freesound API (free, CC0 filter): short, clean sound effects. Previews token se download hote hain.
Key: freesound.org/apiv2/apply . Cache: assets/sfx_cache/<kind>.wav — ek dafa download, phir offline."""
import subprocess
from pathlib import Path
import httpx
from ..config import settings, ROOT
from ..llm import note

CACHE = ROOT / "assets" / "sfx_cache"
API = "https://freesound.org/apiv2/search/text/"
MUSIC_QUERIES = ["soft ambient background loop", "calm lofi chill loop", "gentle piano ambient loop"]
QUERIES = {                 # sfx kind -> search query (short, soft, UI-style sounds)
    "whoosh": "whoosh swish transition short",
    "tick": "ui soft click tick",
    "impact": "soft impact thud hit short",
    "ding": "soft notification chime ding",
    "pop": "soft bubble pop short",
}


def available() -> bool:
    return bool(settings().get("freesound_api_key"))


def _search(query: str, key: str):
    r = httpx.get(API, params={
        "query": query, "token": key, "page_size": 15, "sort": "downloads_desc",
        "filter": 'duration:[0.15 TO 1.8] license:"Creative Commons 0"',
        "fields": "id,name,duration,avg_rating,num_downloads,previews"}, timeout=30)
    if r.status_code in (401, 403):
        raise RuntimeError("Freesound key galat hai")
    r.raise_for_status()
    res = r.json().get("results", [])
    res = [x for x in res if x.get("previews", {}).get("preview-hq-mp3")]
    res.sort(key=lambda x: (x.get("avg_rating") or 0) * 2 + min(x.get("num_downloads") or 0, 5000) / 1000, reverse=True)
    return res


def get(kind: str) -> Path | None:
    """Cached file ya Freesound se download. Fail ho to None (caller built-in use karega)."""
    out = CACHE / f"{kind}.wav"
    if out.exists():
        return out
    key = settings().get("freesound_api_key")
    if not key or kind not in QUERIES:
        return None
    try:
        CACHE.mkdir(parents=True, exist_ok=True)
        hits = _search(QUERIES[kind], key)
        if not hits:
            return None
        h = hits[0]
        mp3 = CACHE / f"{kind}.mp3"
        with httpx.stream("GET", h["previews"]["preview-hq-mp3"], params={"token": key},
                          follow_redirects=True, timeout=60) as r:
            r.raise_for_status()
            mp3.write_bytes(b"".join(r.iter_bytes()))
        subprocess.run([settings()["ffmpeg_path"], "-y", "-loglevel", "error", "-i", str(mp3), "-ac", "1", "-ar", "48000",
                        "-af", "silenceremove=start_periods=1:start_threshold=-50dB,loudnorm=I=-24:TP=-4:LRA=7",
                        str(out)], check=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        mp3.unlink(missing_ok=True)
        (CACHE / f"{kind}.txt").write_text(f"{h['name']} (freesound id {h['id']}, CC0)", encoding="utf-8")
        note(f"Freesound: '{kind}' sound mili: {h['name']}")
        return out
    except Exception as e:
        note(f"Freesound '{kind}' fail: {str(e)[:100]} (built-in sound use hogi)")
        return None


def get_music() -> Path | None:
    """CC0 background loop (20-120s) — copyright-free, attribution nahi chahiye. Cached."""
    mc = ROOT / "assets" / "music_cache"
    out = mc / "bg.wav"
    if out.exists():
        return out
    key = settings().get("freesound_api_key")
    if not key:
        return None
    try:
        mc.mkdir(parents=True, exist_ok=True)
        for q in MUSIC_QUERIES:
            r = httpx.get(API, params={"query": q, "token": key, "page_size": 12, "sort": "rating_desc",
                                       "filter": 'duration:[20 TO 120] license:"Creative Commons 0"',
                                       "fields": "id,name,duration,avg_rating,previews"}, timeout=30)
            r.raise_for_status()
            hits = [x for x in r.json().get("results", []) if x.get("previews", {}).get("preview-hq-mp3")]
            if not hits:
                continue
            h = hits[0]
            mp3 = mc / "bg.mp3"
            with httpx.stream("GET", h["previews"]["preview-hq-mp3"], params={"token": key},
                              follow_redirects=True, timeout=120) as resp:
                resp.raise_for_status()
                mp3.write_bytes(b"".join(resp.iter_bytes()))
            subprocess.run([settings()["ffmpeg_path"], "-y", "-loglevel", "error", "-i", str(mp3), "-ac", "1",
                            "-ar", "48000", "-af", "loudnorm=I=-26:TP=-6:LRA=7", str(out)], check=True,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            mp3.unlink(missing_ok=True)
            (mc / "bg.txt").write_text(f"{h['name']} (freesound id {h['id']}, CC0)", encoding="utf-8")
            note(f"Freesound music: {h['name']}")
            return out
    except Exception as e:
        note(f"Freesound music fail: {str(e)[:100]} (built-in ambient use hoga)")
    return None
