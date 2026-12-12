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


def analyze(paths, face=None, frame_w=540):
    """Frames ka stats + (agar face box ho) chehre ki roshni alag se. face = layout ka face box (1080x1920 coords)."""
    stats, face_l = [], []
    for _, p in paths:
        im = Image.open(p).convert("RGB")
        a = np.asarray(im).astype(np.float32) / 255.0
        luma = 0.2126 * a[..., 0] + 0.7152 * a[..., 1] + 0.0722 * a[..., 2]
        hsv = np.asarray(im.convert("HSV")).astype(np.float32) / 255.0
        sharp = np.asarray(im.convert("L").filter(ImageFilter.FIND_EDGES)).astype(np.float32).var()
        stats.append({"mean": float(luma.mean()), "std": float(luma.std()), "sat": float(hsv[..., 1].mean()),
                      "rb": float(a[..., 0].mean() - a[..., 2].mean()), "sharp": float(sharp)})
        if face:
            k = im.width / 1080.0          # layout 1080 wide, sample frames chhote
            x0, y0 = int(face["x"] * k), int(face["y"] * k)
            x1, y1 = int((face["x"] + face["w"]) * k), int((face["y"] + face["h"]) * k)
            reg = luma[max(0, y0 + (y1 - y0) // 4):max(1, y1), max(0, x0):max(1, x1)]
            if reg.size > 50:
                face_l.append(float(np.median(reg)))
    keys = ["mean", "std", "sat", "rb"]
    avg = {k: float(np.mean([s[k] for s in stats])) for k in keys} if stats else \
        {"mean": .45, "std": .2, "sat": .3, "rb": 0}
    avg["face"] = float(np.mean(face_l)) if face_l else None
    return avg, stats


# Look = (S-curve points, shadow RGB tint, highlight RGB tint, saturation boost)
LOOKS = {
    "cinematic": ([(0, .03), (.2, .15), (.5, .5), (.8, .86), (1, .99)], (-.05, .0, .07), (.06, .02, -.06), .22),
    "warm": ([(0, .03), (.25, .2), (.7, .76), (1, 1)], (.03, .0, -.03), (.07, .03, -.05), .18),
    "moody": ([(0, .06), (.3, .22), (.7, .72), (1, .93)], (-.04, .0, .07), (.03, .0, -.02), -.08),
    "clean": ([(0, 0), (.25, .21), (.75, .80), (1, 1)], (0, 0, 0), (0, 0, 0), .15),
}


def build_filter(avg: dict, work: Path | None = None, enhance=True) -> str:
    """1) Exposure: chehra target (~0.52 luma) pe, background balance ke sath  2) contrast/saturation auto
    3) creative look (S-curve + split toning, per-channel curves)  4) denoise + sharpen.
    grade_strength (0.5-1.5) look ki shiddat badalta hai. Sab LUT-based = low-end CPU pe tez."""
    s = settings()
    look = s["grade_look"]
    if look == "none":
        return "null"
    k = float(s.get("grade_strength", 1.0))
    clamp = lambda v, lo, hi: max(lo, min(hi, v))
    mean = avg["mean"]
    face = avg.get("face")
    cur = (0.6 * face + 0.4 * mean) if face else mean          # chehre ko zyada ahmiyat
    target = 0.52 if face else 0.47
    gamma = clamp(1.0 + (target - cur) * 1.5, 0.78, 1.45)      # underexposed -> brighten (gamma > 1 roshan karta hai)
    brightness = clamp((target - cur) * 0.18, -0.06, 0.08)
    contrast = clamp(1.0 + (0.23 - avg["std"]) * 1.6, 0.98, 1.30)
    pts, sh, hi, vib = LOOKS.get(look, LOOKS["cinematic"])
    saturation = clamp(1.0 + (0.36 - avg["sat"]) * 1.3 + vib * k, 0.9, 1.6)
    cast = clamp(-avg["rb"] * 0.7, -0.10, 0.10)
    xs, ys = zip(*pts)
    grid = [0, .1, .25, .4, .55, .7, .85, 1]
    chans = []
    for ci, name in enumerate("rgb"):
        cfix = (cast, 0, -cast)[ci] * 0.5
        out = []
        for x in grid:
            base = x + (float(np.interp(x, xs, ys)) - x) * k             # strength: S-curve ko identity se blend
            y = base + (sh[ci] * (1 - x) ** 2 + hi[ci] * x ** 2) * k + cfix * 4 * x * (1 - x)
            out.append(f"{x:.2f}/{clamp(y, 0, 1):.3f}")
        chans.append(f"{name}='{' '.join(out)}'")
    parts = [f"eq=brightness={brightness:.3f}:contrast={contrast:.3f}:saturation={saturation:.3f}:gamma={gamma:.3f}",
             f"curves={':'.join(chans)}"]
    if enhance and s.get("video_enhance", True):
        parts.append("hqdn3d=2.2:1.8:5:4")                    # phone ka grain/compression noise kam
        parts.append("unsharp=5:5:0.9:3:3:0.35")              # clarity + sharpness
    return ",".join(parts)


def compare_image(work: Path, grade_filter: str, t: float, out: Path, log=print):
    """Before/after: ek frame ungraded aur graded, side by side (UI me dikhta hai)."""
    ff.run(["-ss", t, "-i", "cut.mp4", "-frames:v", "1", "-vf", "scale=540:-2", "-q:v", "3", "cmp_before.jpg"], cwd=work)
    ff.run(["-ss", t, "-i", "cut.mp4", "-frames:v", "1", "-vf", f"scale=540:-2,{grade_filter}", "-q:v", "3",
            "cmp_after.jpg"], cwd=work)
    a, b = Image.open(work / "cmp_before.jpg"), Image.open(work / "cmp_after.jpg")
    im = Image.new("RGB", (a.width * 2 + 8, a.height), (255, 255, 255))
    im.paste(a, (0, 0))
    im.paste(b, (a.width + 8, 0))
    im.save(out, quality=88)


def best_frames(paths, stats, k=4):
    scored = []
    for (t, p), s in zip(paths, stats):
        score = s["sharp"] * (1 - abs(s["mean"] - 0.48))
        scored.append((score, t, p))
    scored.sort(reverse=True)
    return [(t, p) for _, t, p in scored[:k]]
