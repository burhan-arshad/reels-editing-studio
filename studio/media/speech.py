"""Audio Agent + Transcriber + Jump-cut Agent.
1) voice clean (noise reduction + compression + loudness)  2) faster-whisper word timestamps
3) pauses/silence cut (jump cuts) aur word times ko naye timeline pe shift karna."""
import threading
from pathlib import Path
from ..config import settings
from . import ff

_model, _model_name, _mlock = None, None, threading.Lock()


def clean_voice(src: Path, out_wav: Path):
    """Voice enhancement: RNNoise (speech ke liye trained AI denoiser, ffmpeg arnndn) -> halka residual denoise
    -> EQ (mud kam, presence zyada) -> de-esser -> compressor -> loudness normalize."""
    from ..config import ROOT
    s = settings()
    mode = s.get("voice_enhance", "rnnoise")
    models = ROOT / "assets" / "models"
    if mode == "off":
        af, cwd = "loudnorm=I=-16:TP=-1.5:LRA=9", None
    elif mode == "basic" or not (models / "bd.rnnn").exists():
        af = (f"highpass=f=80,lowpass=f=13000,afftdn=nr={int(s['denoise_strength'])}:nf=-30:tn=1,"
              "acompressor=threshold=-20dB:ratio=3:attack=5:release=120:makeup=2,loudnorm=I=-16:TP=-1.5:LRA=9")
        cwd = None
    else:
        af = ("highpass=f=75,arnndn=m=bd.rnnn:mix=0.95,afftdn=nr=5:nf=-38:tn=1,"
              "equalizer=f=220:t=q:w=1.2:g=-2,equalizer=f=3200:t=q:w=1.0:g=2.5,deesser=i=0.2,"
              "acompressor=threshold=-21dB:ratio=3:attack=6:release=140:makeup=2,loudnorm=I=-16:TP=-1.5:LRA=8")
        cwd = models                     # arnndn ka model path relative (Windows 'C:' filter me masla karta hai)
    ff.run(["-i", Path(src).resolve(), "-vn", "-ac", "1", "-ar", "48000", "-af", af, Path(out_wav).resolve()], cwd=cwd)


def _get_model():
    global _model, _model_name
    name = settings()["whisper_model"]
    with _mlock:
        if _model is None or _model_name != name:
            from faster_whisper import WhisperModel
            import os
            _model = WhisperModel(name, device="cpu", compute_type="int8", cpu_threads=os.cpu_count() or 4)
            _model_name = name
    return _model


URDU_PROMPT = "یہ ویڈیو اردو میں ہے۔ بولنے والا اردو میں سمجھا رہا ہے اور کبھی کبھی machine learning اور dataset جیسے انگریزی الفاظ بھی استعمال کرتا ہے۔"


def latin_ratio(segs):
    toks = [w["w"] for sg in segs for w in sg["words"]]
    if not toks:
        return 0.0
    return sum(1 for t in toks if all(ord(ch) < 128 for ch in t)) / len(toks)


def _asr(wav: Path, prompt: str):
    s = settings()
    prov = s.get("asr_provider", "auto")
    if prov in ("auto", "groq"):
        from ..integrations import groq_stt
        from ..llm import note
        if groq_stt.available():
            try:
                return groq_stt.transcribe(wav, s["whisper_language"] or "ur", prompt), "groq-large-v3"
            except Exception as e:
                note(f"Groq ASR fail ({str(e)[:100]}), local Whisper pe ja raha hoon")
        elif prov == "groq":
            raise RuntimeError("Groq API key missing (ASR)")
    segments, _ = _get_model().transcribe(
        str(wav), language=s["whisper_language"] or None, word_timestamps=True,
        vad_filter=True, beam_size=int(s.get("whisper_beam", 1)), initial_prompt=prompt or None)
    out = []
    for seg in segments:
        words = [{"w": w.word.strip(), "start": float(w.start), "end": float(w.end)}
                 for w in (seg.words or []) if w.word.strip()]
        out.append({"start": float(seg.start), "end": float(seg.end), "text": seg.text.strip(), "words": words})
    return out, "local-whisper"


def transcribe(wav: Path, hint: str = ""):
    """Boli gayi baat Urdu script me (phir captioner Roman Urdu banata hai).
    NOTE: ASR ko English prompt kabhi nahi dete — isse Whisper English me likhne/translate karne lagta hai."""
    from ..llm import note
    segs, engine = _asr(wav, URDU_PROMPT)
    r = latin_ratio(segs)
    note(f"ASR ({engine}): {sum(len(x['words']) for x in segs)} words, {r * 100:.0f}% Latin letters")
    if r > 0.5:                               # Urdu bola gaya tha lekin English aa gayi -> bina prompt ke dobara
        note("ASR ne zyada English diya, bina prompt ke dobara try")
        segs2, _ = _asr(wav, "")
        if latin_ratio(segs2) < r:
            segs = segs2
    return segs


def silence_intervals(wav: Path, duration: float, max_pause: float):
    """Audio ki loudness se pauses dhoondo (Whisper miss kare tab bhi koi bolna nahi katega).
    Threshold har video ke apne noise floor se banta hai (shor wali recording me bhi kaam kare)."""
    import wave
    import numpy as np
    with wave.open(str(wav), "rb") as w:
        sr, n, ch, sw = w.getframerate(), w.getnframes(), w.getnchannels(), w.getsampwidth()
        raw = w.readframes(n)
    x = np.frombuffer(raw, dtype=np.int16 if sw == 2 else np.int32).astype(np.float32)
    if ch > 1:
        x = x.reshape(-1, ch).mean(1)
    hop = int(sr * 0.03)
    frames = len(x) // hop
    if frames < 10:
        return [(0.0, duration)]
    rms = np.sqrt((x[:frames * hop].reshape(frames, hop) ** 2).mean(1) + 1e-9)
    db = 20 * np.log10(rms / 32768 + 1e-9)
    floor, loud = np.percentile(db, 10), np.percentile(db, 90)
    thr = max(floor + 0.35 * (loud - floor), loud - 30)       # floor aur speech ke beech
    speech = db > thr
    min_sil = int(max_pause / 0.03)
    pad = 0.12
    keep, i = [], 0
    start = None
    while i < frames:
        if speech[i]:
            if start is None:
                start = i
            i += 1
            continue
        j = i
        while j < frames and not speech[j]:
            j += 1
        if start is not None and (j - i >= min_sil or j == frames):
            keep.append((max(0.0, start * 0.03 - pad), min(duration, i * 0.03 + pad)))
            start = None
        i = j
    if start is not None:
        keep.append((max(0.0, start * 0.03 - pad), duration))
    merged = []
    for a, b in keep:
        if merged and a <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], b))
        elif b - a > 0.15:
            merged.append((a, b))
    return [(round(a, 3), round(b, 3)) for a, b in merged] or [(0.0, duration)]


def keep_intervals(segments, duration, max_pause):
    words = [w for s in segments for w in s["words"]]
    if not words:
        return [(0.0, duration)]
    pad = 0.12
    iv = []
    cs, ce = max(0.0, words[0]["start"] - pad), words[0]["end"] + pad
    for w in words[1:]:
        if w["start"] - ce > max_pause:
            iv.append((cs, ce))
            cs = max(ce, w["start"] - pad)
        ce = max(ce, w["end"] + pad)
    iv.append((cs, min(ce, duration)))
    return [(round(a, 3), round(b, 3)) for a, b in iv if b - a > 0.15]


def remap(t, intervals):
    off = 0.0
    for a, b in intervals:
        if t < a:
            return off
        if t <= b:
            return off + (t - a)
        off += b - a
    return off


def cut_video(raw: Path, clean_wav: Path, intervals, out: Path, workdir: Path, log=print):
    """Pauses kaato + yahin 9:16 (1080x1920) pe scale/crop kar do, taake baad ke steps
    (grade frames, render) halki file pe chalein. 4K phone video ho to ye sab se bari bachat hai."""
    s = settings()
    fps, W, H = int(s["fps"]), int(s["width"]), int(s["height"])
    expr = "+".join(f"between(t,{a},{b})" for a, b in intervals)
    gf = workdir / "cut_graph.txt"
    total = sum(b - a for a, b in intervals)

    def builder(hw):
        def build(enc, pix):
            gf.write_text(f"[0:v]fps={fps},select='{expr}',setpts=N/{fps}/TB,"
                          f"scale={W}:{H}:force_original_aspect_ratio=increase:flags=lanczos,crop={W}:{H},setsar=1,format={pix}[v];"
                          f"[1:a]aselect='{expr}',asetpts=N/SR/TB[a]", encoding="utf-8")
            return [*(ff.decode_args() if hw else []), "-i", str(raw), "-i", clean_wav.name,
                    *ff.graph_args(gf), "-map", "[v]", "-map", "[a]", *enc,
                    "-c:a", "aac", "-b:a", "192k", out.name]
        return build
    try:
        ff.run_encode(builder(True), cwd=workdir, log=log, intermediate=True, duration=total, label="cut")
    except ff.FFError:
        if not s["hw_decode"]:
            raise
        log("GPU decode fail, CPU decode se dobara...")
        ff.run_encode(builder(False), cwd=workdir, log=log, intermediate=True, duration=total, label="cut")


def shift_segments(segments, intervals):
    out = []
    for s in segments:
        words = [{"w": w["w"], "start": round(remap(w["start"], intervals), 3),
                  "end": round(remap(w["end"], intervals), 3)} for w in s["words"]]
        out.append({"start": round(remap(s["start"], intervals), 3),
                    "end": round(remap(s["end"], intervals), 3), "text": s["text"], "words": words})
    return out


def roman_words(segments, roman_lines):
    """Roman line ke words ko whisper ke word timings pe map karo.
    Count barabar -> 1:1. Warna har roman word ko proportional whisper word ka time milta hai
    (whisper words me pauses hon to captions bhi wahan rukte hain)."""
    out = []
    for seg, line in zip(segments, roman_lines):
        toks = [t for t in str(line).split() if t]
        if not toks:
            continue
        ws = seg["words"] or [{"start": seg["start"], "end": seg["end"]}]
        n, m = len(toks), len(ws)
        if n == m:
            out += [{"w": t, "start": w["start"], "end": w["end"]} for t, w in zip(toks, ws)]
            continue
        for j, t in enumerate(toks):
            a_pos, b_pos = j * m / n, (j + 1) * m / n
            ia, ib = min(m - 1, int(a_pos)), min(m - 1, max(int(a_pos), int(b_pos - 1e-6)))
            wa, wb = ws[ia], ws[ib]
            st = wa["start"] + (wa["end"] - wa["start"]) * (a_pos - ia) if ia == ib else wa["start"]
            en = wa["start"] + (wa["end"] - wa["start"]) * min(1, b_pos - ia) if ia == ib else wb["end"]
            out.append({"w": t, "start": round(st, 3), "end": round(max(en, st + 0.08), 3)})
    return out


def chunk_words(words, per=3, max_len=1.4):
    chunks, cur = [], []
    for w in words:
        if cur and (len(cur) >= per or w["end"] - cur[0]["start"] > max_len or w["start"] - cur[-1]["end"] > 0.5):
            chunks.append(cur)
            cur = []
        cur.append(w)
    if cur:
        chunks.append(cur)
    return [{"start": c[0]["start"], "end": c[-1]["end"], "words": c,
             "text": " ".join(x["w"] for x in c)} for c in chunks]
