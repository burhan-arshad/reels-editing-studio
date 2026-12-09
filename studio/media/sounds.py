"""Sound Design Agent: built-in sound effects (whoosh, pop, ding, typing, impact, riser) aur ek soft
lo-fi music loop — numpy se generate hote hain, koi download nahi. User apni files assets/sfx me
same naam se rakhe (whoosh.wav, pop.mp3 ...) to wo use hoti hain."""
import random, wave
from pathlib import Path
import numpy as np
from ..config import settings, DATA

SR = 44100
BUILTIN = DATA / "builtin_audio"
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


def whoosh(d=0.5):
    rng = np.random.default_rng(1)
    t = _t(d)
    env = np.sin(np.pi * np.clip(t / d, 0, 1)) ** 2
    up = _lowpass_sweep(rng.standard_normal(len(t)), 300, 5000)
    return up * env


def pop(d=0.12):
    t = _t(d)
    f = 900 * np.exp(-t * 30) + 180
    ph = 2 * np.pi * np.cumsum(f) / SR
    return np.sin(ph) * np.exp(-t * 35)


def ding(d=1.3):
    t = _t(d)
    return (np.sin(2 * np.pi * 1318.5 * t) + 0.45 * np.sin(2 * np.pi * 2637 * t)
            + 0.2 * np.sin(2 * np.pi * 3955.5 * t)) * np.exp(-t * 4) * np.minimum(1, t * 400)


def click(d=0.03, seed=0):
    rng = np.random.default_rng(seed)
    t = _t(d)
    n = rng.standard_normal(len(t))
    n = n - np.convolve(n, np.ones(6) / 6, mode="same")  # high-pass
    return n * np.exp(-t * 180)


def typing(d=1.4):
    out = np.zeros(int(SR * d))
    rng = random.Random(3)
    pos = 0.02
    while pos < d - 0.05:
        c = click(seed=int(pos * 1000)) * rng.uniform(0.5, 1.0)
        i = int(pos * SR)
        out[i:i + len(c)] += c[:len(out) - i]
        pos += rng.uniform(0.06, 0.13)
    return out


def impact(d=0.9):
    rng = np.random.default_rng(5)
    t = _t(d)
    f = 120 * np.exp(-t * 6) + 42
    sub = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 4.5)
    hit = _lowpass_sweep(rng.standard_normal(len(t)), 3000, 400) * np.exp(-t * 25)
    return sub + 0.6 * hit


def riser(d=1.2):
    rng = np.random.default_rng(7)
    t = _t(d)
    env = (t / d) ** 2
    tone = np.sin(2 * np.pi * np.cumsum(np.linspace(200, 1400, len(t))) / SR)
    noise = _lowpass_sweep(rng.standard_normal(len(t)), 400, 7000)
    return (0.5 * tone + noise) * env


def lofi_loop(bars=8, bpm=82):
    """Soft chords (Am-F-C-G) + kick + hat. Placeholder music: apna track assets/music me dalo."""
    beat = 60 / bpm
    bar = beat * 4
    total = int(SR * bar * bars)
    out = np.zeros(total)
    chords = [[220.0, 261.6, 329.6], [174.6, 220.0, 261.6], [130.8, 164.8, 196.0], [196.0, 246.9, 293.7]]
    tb = _t(bar)
    for b in range(bars):
        ch = chords[b % 4]
        pad = sum(np.sin(2 * np.pi * f * tb) + 0.3 * np.sin(2 * np.pi * 2 * f * tb + 0.5) for f in ch)
        pad *= np.minimum(1, tb * 3) * np.minimum(1, (bar - tb) * 3) * 0.12
        i = int(b * bar * SR)
        out[i:i + len(pad)] += pad[:total - i]
    k = impact(0.35) * 0.5
    rng = np.random.default_rng(9)
    for n in range(bars * 4):
        i = int(n * beat * SR)
        if n % 2 == 0:
            out[i:i + len(k)] += k[:total - i]
        h = rng.standard_normal(int(0.04 * SR)) * np.exp(-_t(0.04) * 120) * 0.05
        j = int((n + 0.5) * beat * SR)
        out[j:j + len(h)] += h[:max(0, total - j)]
    return out


GEN = {"whoosh": whoosh, "pop": pop, "ding": ding, "typing": typing, "impact": impact,
       "riser": riser, "click": click}


def ensure_builtin():
    BUILTIN.mkdir(parents=True, exist_ok=True)
    for name, fn in GEN.items():
        p = BUILTIN / f"{name}.wav"
        if not p.exists():
            _write(p, fn())
    m = BUILTIN / "lofi_loop.wav"
    if not m.exists():
        _write(m, lofi_loop())


def sfx(name: str) -> Path:
    """User ki file (assets/sfx/<name>.*) ho to wo, warna built-in."""
    folder = Path(settings()["sfx_dir"])
    if folder.exists():
        for f in folder.iterdir():
            if f.stem.lower() == name and f.suffix.lower() in AUDIO_EXT:
                return f
    ensure_builtin()
    return BUILTIN / f"{name}.wav"


def music() -> Path:
    folder = Path(settings()["music_dir"])
    files = [f for f in folder.glob("*") if f.suffix.lower() in AUDIO_EXT] if folder.exists() else []
    if files:
        return random.choice(files)
    ensure_builtin()
    return BUILTIN / "lofi_loop.wav"
