"""Sound Design Agent: built-in sound effects (whoosh, pop, ding, typing, impact, riser) aur ek soft
lo-fi music loop — numpy se generate hote hain, koi download nahi. User apni files assets/sfx me
same naam se rakhe (whoosh.wav, pop.mp3 ...) to wo use hoti hain."""
import random, wave
from pathlib import Path
import numpy as np
from ..config import settings, DATA

SR = 44100
BUILTIN = DATA / "builtin_audio_v3"
BUNDLED = Path(__file__).resolve().parent.parent.parent / "assets" / "sfx_builtin"
NAMES = ["whoosh", "pop", "ding", "typing", "impact", "riser", "click"]
AUDIO_EXT = (".wav", ".mp3", ".m4a", ".ogg", ".aac", ".flac")


def _write(path: Path, x: np.ndarray):
    x = np.clip(x / (np.max(np.abs(x)) + 1e-9) * 0.9, -1, 1)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((x * 32767).astype(np.int16).tobytes())


def _t(d):
    return np.arange(int(SR * d)) / SR


def _lowpass_sweep(x, f0, f1):
    """One-pole low-pass jiska cutoff time ke sath move karta hai."""
    fc = np.linspace(f0, f1, len(x))
    a = np.exp(-2 * np.pi * fc / SR)
    y, prev = np.empty_like(x), 0.0
    for i in range(len(x)):
        prev = (1 - a[i]) * x[i] + a[i] * prev
        y[i] = prev
    return y


def whoosh(d=0.45):
    rng = np.random.default_rng(1)
    t = _t(d)
    env = np.sin(np.pi * np.clip(t / d, 0, 1)) ** 2.5
    n = _lowpass_sweep(rng.standard_normal(len(t)), 500, 3200)
    n = n - _lowpass_sweep(n.copy(), 120, 120)          # low rumble hatao
    return n * env


def tick(d=0.07):
    t = _t(d)
    return (np.sin(2 * np.pi * 1700 * t) + 0.35 * np.sin(2 * np.pi * 3400 * t)) * np.exp(-t * 70) * np.minimum(1, t * 900)


def impact(d=0.5):
    t = _t(d)
    f = 95 * np.exp(-t * 9) + 48
    sub = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 7) * np.minimum(1, t * 250)
    rng = np.random.default_rng(5)
    hit = _lowpass_sweep(rng.standard_normal(len(t)), 1800, 300) * np.exp(-t * 40) * 0.25
    return sub + hit


def ding(d=0.8):
    t = _t(d)
    return (np.sin(2 * np.pi * 1046.5 * t) + 0.3 * np.sin(2 * np.pi * 2093 * t)) * np.exp(-t * 6.5) * np.minimum(1, t * 600)


def _fft_reverb(x, seconds=2.0, wet=0.45, seed=3):
    rng = np.random.default_rng(seed)
    t = _t(seconds)
    ir = rng.standard_normal(len(t)) * np.exp(-t * 3.2)
    ir[: int(0.01 * SR)] = 0
    n = len(x) + len(ir)
    size = 1 << (n - 1).bit_length()
    y = np.fft.irfft(np.fft.rfft(x, size) * np.fft.rfft(ir, size), size)[: len(x)]
    y = y / (np.max(np.abs(y)) + 1e-9) * np.max(np.abs(x))
    return x * (1 - wet) + y * wet


def ambient_loop(chord_sec=4.5):
    """Bahut halka, soft ambient pad (drums nahi): Cmaj7 - Am7 - Fmaj7 - G6, bells ke sath. Seamless loop.
    Poori tarah generated = copyright-free."""
    prog = [[48, 55, 59, 64], [45, 52, 57, 60], [41, 48, 52, 57], [43, 50, 55, 59]]
    total = chord_sec * len(prog)
    n = int(SR * total)
    out = np.zeros(n + int(SR * 3))
    mid = lambda m: 440.0 * 2 ** ((m - 69) / 12)
    for ci, chord in enumerate(prog):
        start = int(ci * chord_sec * SR)
        dur = chord_sec + 2.5
        t = _t(dur)
        env = np.minimum(1, t / 1.6) * np.minimum(1, (dur - t) / 2.0)
        for k, m in enumerate(chord):
            f = mid(m)
            tone = sum(np.sin(2 * np.pi * f * (1 + dt) * t + ph) for dt, ph in ((0, 0), (0.0018, 1.1), (-0.0015, 2.3)))
            tone += 0.25 * np.sin(2 * np.pi * 2 * f * t + 0.7)
            trem = 1 + 0.08 * np.sin(2 * np.pi * (0.16 + 0.03 * k) * t + k)
            out[start:start + len(t)] += tone * env * trem * 0.05
    rng = np.random.default_rng(11)
    pent = [72, 74, 76, 79, 81, 84]
    for i in range(int(total / 1.9)):
        m = pent[rng.integers(len(pent))]
        t = _t(2.4)
        bell = (np.sin(2 * np.pi * mid(m) * t) + 0.35 * np.sin(2 * np.pi * mid(m) * 2.76 * t)) * np.exp(-t * 2.6)
        st = int((0.6 + i * 1.9 + rng.uniform(0, 0.5)) * SR)
        out[st:st + len(t)] += bell[: len(out) - st] * 0.035 * np.minimum(1, t * 120)
    out[:int(SR * 3)] += out[n:n + int(SR * 3)]          # tail ko shuru me mila do -> seamless loop
    x = _lowpass_sweep(out[:n], 3200, 3200)
    return _fft_reverb(x, 2.2, 0.5)


GEN = {"whoosh": whoosh, "tick": tick, "pop": tick, "impact": impact, "ding": ding}
ALIAS = {"typing": "tick", "click": "tick", "riser": "whoosh"}


def ensure_builtin():
    BUILTIN.mkdir(parents=True, exist_ok=True)
    for name, fn in GEN.items():
        p = BUILTIN / f"{name}.wav"
        if not p.exists():
            _write(p, fn())
    m = BUILTIN / "ambient_loop.wav"
    if not m.exists():
        _write(m, ambient_loop())


def sfx(name: str) -> Path:
    """Priority: tumhari file (assets/sfx/<name>.*) > Freesound CC0 (key ho) > bundled Kenney CC0 > built-in synth."""
    name = ALIAS.get(name, name)
    folder = Path(settings()["sfx_dir"])
    if folder.exists():
        for f in folder.iterdir():
            if f.stem.lower() == name and f.suffix.lower() in AUDIO_EXT:
                return f
    from ..integrations import freesound
    fs = freesound.get(name)
    if fs:
        return fs
    if (BUNDLED / f"{name}.wav").exists():
        return BUNDLED / f"{name}.wav"
    ensure_builtin()
    return BUILTIN / f"{name}.wav"


def music():
    """Priority: tumhare tracks (assets/music) > Freesound CC0 background loop (key ho) > built-in soft ambient pad.
    Sab copyright-free. Settings me music_mode=off se band."""
    s = settings()
    if s.get("music_mode", "auto") == "off":
        return None
    folder = Path(s["music_dir"])
    files = [f for f in folder.glob("*") if f.suffix.lower() in AUDIO_EXT] if folder.exists() else []
    if files:
        return random.choice(files)
    from ..integrations import freesound
    fm = freesound.get_music()
    if fm:
        return fm
    ensure_builtin()
    return BUILTIN / "ambient_loop.wav"
