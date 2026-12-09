"""Color Grading Agent: video se random frames nikal ke analyze karta hai (brightness, contrast,
saturation, color cast) aur us hisaab se FFmpeg grade filter banata hai. Thumbnail candidates bhi yahin se."""
import random
from pathlib import Path
import numpy as np
from PIL import Image, ImageFilter
from ..config import settings
from . import ff


def sample_frames(video: Path, duration: float, outdir: Path, n=8, width=540):
    outdir.mkdir(exist_ok=True)
    rnd = random.Random(42)
    times = sorted({round(rnd.uniform(0.8, max(1.0, duration - 0.8)), 2) for _ in range(n)})
    paths = []
    for i, t in enumerate(times):
        p = outdir / f"frame_{i:02d}.jpg"
        try:
            ff.run(["-ss", t, "-i", video, "-frames:v", "1", "-vf", f"scale={width}:-2", "-q:v", "3", p])
            paths.append((t, p))
        except ff.FFError:
            pass
    return paths


def analyze(paths):
    stats = []
    for _, p in paths:
        im = Image.open(p).convert("RGB")
        a = np.asarray(im).astype(np.float32) / 255.0
        luma = 0.2126 * a[..., 0] + 0.7152 * a[..., 1] + 0.0722 * a[..., 2]
        hsv = np.asarray(im.convert("HSV")).astype(np.float32) / 255.0
        sharp = np.asarray(im.convert("L").filter(ImageFilter.FIND_EDGES)).astype(np.float32).var()
        stats.append({"mean": float(luma.mean()), "std": float(luma.std()), "sat": float(hsv[..., 1].mean()),
                      "rb": float(a[..., 0].mean() - a[..., 2].mean()), "sharp": float(sharp)})
    keys = ["mean", "std", "sat", "rb"]
    avg = {k: float(np.mean([s[k] for s in stats])) for k in keys} if stats else \
        {"mean": .45, "std": .2, "sat": .3, "rb": 0}
    return avg, stats


# Look = (S-curve points, shadow RGB tint, highlight RGB tint, vibrance)
LOOKS = {
    "cinematic": ([(0, .02), (.25, .21), (.5, .5), (.75, .80), (1, .98)], (-.035, .0, .045), (.035, .01, -.035), .25),
    "warm": ([(0, .02), (.3, .27), (.7, .74), (1, 1)], (.02, .0, -.02), (.04, .015, -.035), .2),
    "moody": ([(0, .05), (.3, .24), (.7, .72), (1, .94)], (-.025, .0, .05), (.02, .0, -.01), -.1),
    "clean": ([(0, 0), (.25, .23), (.75, .78), (1, 1)], (0, 0, 0), (0, 0, 0), .15),
}


def build_filter(avg: dict, work: Path | None = None) -> str:
    """Auto-correction (eq) + creative look (per-channel curves: S-curve + split toning + cast fix).
    Dono filters LUT-based hain = low-end CPU pe bhi tez. Pehle 'colorbalance/vibrance' 5x slow the."""
    look = settings()["grade_look"]
    if look == "none":
        return "null"
    clamp = lambda v, lo, hi: max(lo, min(hi, v))
    brightness = clamp((0.46 - avg["mean"]) * 0.6, -0.10, 0.12)
    contrast = clamp(1.0 + (0.22 - avg["std"]) * 1.5, 0.95, 1.25)
    pts, sh, hi, vib = LOOKS.get(look, LOOKS["cinematic"])
    saturation = clamp(1.0 + (0.34 - avg["sat"]) * 1.2 + vib * 0.4, 0.85, 1.45)
    gamma = clamp(1.0 + (0.45 - avg["mean"]) * 0.8, 0.88, 1.2)
    cast = clamp(-avg["rb"] * 0.7, -0.10, 0.10)
    xs, ys = zip(*pts)
    grid = [0, .1, .25, .4, .55, .7, .85, 1]
    chans = []
    for ci, name in enumerate("rgb"):
        cfix = (cast, 0, -cast)[ci] * 0.5
        out = []
        for x in grid:
            y = float(np.interp(x, xs, ys)) + sh[ci] * (1 - x) ** 2 + hi[ci] * x ** 2 + cfix * 4 * x * (1 - x)
            out.append(f"{x:.2f}/{clamp(y, 0, 1):.3f}")
        chans.append(f"{name}='{' '.join(out)}'")
    return (f"eq=brightness={brightness:.3f}:contrast={contrast:.3f}:saturation={saturation:.3f}:gamma={gamma:.3f},"
            f"curves={':'.join(chans)},unsharp=3:3:0.5:3:3:0")


def best_frames(paths, stats, k=4):
    scored = []
    for (t, p), s in zip(paths, stats):
        score = s["sharp"] * (1 - abs(s["mean"] - 0.48))
        scored.append((score, t, p))
    scored.sort(reverse=True)
    return [(t, p) for _, t, p in scored[:k]]
