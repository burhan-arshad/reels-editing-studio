"""FFmpeg/FFprobe helpers."""
import json, re, subprocess, functools
from pathlib import Path
from ..config import settings

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class FFError(RuntimeError):
    pass


def run(args, cwd=None, timeout=None):
    cmd = [settings()["ffmpeg_path"], "-hide_banner", "-y", "-loglevel", "error"] + [str(a) for a in args]
    p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, encoding="utf-8",
                       errors="replace", timeout=timeout, creationflags=NO_WINDOW)
    if p.returncode != 0:
        raise FFError(f"ffmpeg failed ({p.returncode}): {p.stderr[-1500:]}")
    return p


def probe(path) -> dict:
    cmd = [settings()["ffprobe_path"], "-v", "error", "-print_format", "json",
           "-show_streams", "-show_format", str(path)]
    p = subprocess.run(cmd, capture_output=True, text=True, creationflags=NO_WINDOW)
    if p.returncode != 0:
        raise FFError(f"ffprobe failed: {p.stderr[-500:]}")
    d = json.loads(p.stdout)
    v = next((s for s in d["streams"] if s["codec_type"] == "video"), None)
    a = next((s for s in d["streams"] if s["codec_type"] == "audio"), None)
    return {"duration": float(d["format"].get("duration", 0)),
            "width": int(v["width"]) if v else 0, "height": int(v["height"]) if v else 0,
            "has_video": v is not None, "has_audio": a is not None}


@functools.lru_cache(maxsize=1)
def major_version() -> int:
    try:
        p = subprocess.run([settings()["ffmpeg_path"], "-version"], capture_output=True,
                           text=True, creationflags=NO_WINDOW)
        m = re.search(r"version\D*(\d+)", p.stdout)
        return int(m.group(1)) if m else 7
    except Exception:
        return 7


def graph_args(graph_file: Path):
    """Lambi filtergraph file se pass karo (Windows command-line limit se bachne ke liye)."""
    if major_version() >= 7:
        return ["-/filter_complex", graph_file.name]
    return ["-filter_complex_script", graph_file.name]


def has_filter(name: str) -> bool:
    p = subprocess.run([settings()["ffmpeg_path"], "-hide_banner", "-filters"], capture_output=True,
                       text=True, creationflags=NO_WINDOW)
    return re.search(rf"\s{name}\s", p.stdout) is not None


@functools.lru_cache(maxsize=1)
def qsv_available() -> bool:
    """Intel Quick Sync (HD 520 me hai) ka chhota test encode."""
    try:
        run(["-f", "lavfi", "-i", "color=c=black:s=320x240:r=30:d=0.5", "-vf", "format=nv12",
             "-c:v", "h264_qsv", "-f", "null", "-"], timeout=40)
        return True
    except Exception:
        return False


def encoders(intermediate=False):
    """Koshish ki order: [(args, pix_fmt, name)]. QSV pehle (agar mile), CPU fallback hamesha.
    intermediate=True: beech wali files (tez + high quality, size bari)."""
    s = settings()
    if intermediate:
        cpu = (["-c:v", "libx264", "-preset", "ultrafast", "-crf", "15"], "yuv420p", "libx264 (CPU, fast)")
        qsv = (["-c:v", "h264_qsv", "-preset", "veryfast", "-global_quality", "17", "-look_ahead", "0"],
               "nv12", "h264_qsv (Intel GPU)")
    else:
        cpu = (["-c:v", "libx264", "-preset", s["x264_preset"], "-crf", str(s["crf"])], "yuv420p", "libx264 (CPU)")
        qsv = (["-c:v", "h264_qsv", "-preset", "veryfast", "-global_quality", str(int(s["crf"]) + 2),
                "-look_ahead", "0"], "nv12", "h264_qsv (Intel GPU)")
    enc = s["video_encoder"]
    if enc == "libx264":
        return [cpu]
    if enc == "h264_qsv" or (enc == "auto" and qsv_available()):
        return [qsv, cpu]
    return [cpu]


def decode_args():
    return ["-hwaccel", "auto"] if settings()["hw_decode"] else []


def run_progress(args, cwd=None, duration=0.0, log=print, label=""):
    """ffmpeg chalao aur har ~20% pe progress log karo."""
    import tempfile
    cmd = [settings()["ffmpeg_path"], "-hide_banner", "-y", "-loglevel", "error", "-nostats",
           "-progress", "pipe:1"] + [str(a) for a in args]
    with tempfile.TemporaryFile(mode="w+", encoding="utf-8", errors="replace") as err:
        p = subprocess.Popen(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=err, text=True,
                             encoding="utf-8", errors="replace", creationflags=NO_WINDOW)
        nxt = 20
        for line in p.stdout:
            if line.startswith("out_time_ms=") and duration > 0:
                try:
                    pct = int(int(line.split("=")[1]) / 1e6 / duration * 100)
                except ValueError:
                    continue
                if pct >= nxt:
                    log(f"  {label} {min(pct, 100)}%")
                    nxt = (pct // 20 + 1) * 20
        p.wait()
        if p.returncode != 0:
            err.seek(0)
            raise FFError(f"ffmpeg failed ({p.returncode}): {err.read()[-1500:]}")


def run_encode(build, cwd=None, log=print, intermediate=False, duration=0.0, label=""):
    """build(enc_args, pix_fmt) -> ffmpeg args. GPU encoder fail ho to CPU pe dobara."""
    last = None
    for args, pix, name in encoders(intermediate):
        try:
            run_progress(build(args, pix), cwd=cwd, duration=duration, log=log, label=label)
            log(f"Encoder: {name}")
            return name
        except FFError as e:
            last = e
            log(f"{name} fail, agla try: {str(e)[-200:]}")
    raise last
