"""Renderer — 5 chhote stages (har ek ka apna checkpoint, retry aur progress %):
  1. render_base      cut.mp4  -> base.mp4   color grade, face-centered reframe/zoom, shake, vignette, grain
  2. render_graphics  base.mp4 -> gfx.mp4    animated cards/diagrams/icons Layout-zone me, screen recording, flash, focus-dim
  3. render_captions  gfx.mp4  -> video.mp4  Roman Urdu captions (Layout ki jagah pe), progress bar, handle  [final quality]
  4. mix_audio        voice + ducked music + SFX events -> audio.m4a
  5. mux              video.mp4 + audio.m4a -> final.mp4 (copy, re-encode nahi)"""
from pathlib import Path
from PIL import Image, ImageDraw
from ..config import settings
from . import ff, sounds
from .visuals import font

SFX_VOL = {"whoosh": 0.35, "pop": 0.4, "ding": 0.35, "typing": 0.28, "impact": 0.55, "riser": 0.3, "click": 0.3}
GFX_TYPES = {"keyword", "bullets", "diagram", "code", "cta", "screen"}


def _cfg():
    s = settings()
    return s, int(s["width"]), int(s["height"]), int(s["fps"])


# ---------------- zoom timeline ----------------
def zoom_timeline(D, fps, cut_points, plan, reframe=True):
    """Har frame ka zoom: cuts pe 1.0/1.08 alternate, emphasis pe 1.15, graphics ke waqt 1.0 (face hilay na).
    Piecewise-constant intervals return karta hai -> zoompan me koi jitter nahi."""
    n = int(D * fps) + 1
    z = [1.0] * n
    bounds = [0.0] + sorted(c for c in (cut_points or []) if 0.3 < c < D - 0.3) + [D]
    if reframe:
        for k in range(len(bounds) - 1):
            if k % 2 == 1:
                for i in range(int(bounds[k] * fps), min(n, int(bounds[k + 1] * fps))):
                    z[i] = 1.08
    for zm in plan.get("zooms", []):
        for i in range(int(zm["t"] * fps), min(n, int((zm["t"] + zm["dur"]) * fps))):
            z[i] = float(zm.get("scale", 1.15))
    calm = [(o["start"], o["end"]) for o in plan.get("overlays", []) if o["type"] in GFX_TYPES]
    calm += [(i["start"], i["end"]) for i in plan.get("icons", [])]
    for a, b in calm:
        for i in range(max(0, int(a * fps) - 2), min(n, int(b * fps) + 2)):
            z[i] = 1.0
    out, i = [], 0
    while i < n:
        j = i
        while j + 1 < n and z[j + 1] == z[i]:
            j += 1
        if z[i] != 1.0:
            out.append((round(i / fps, 3), round((j + 1) / fps - 0.001, 3), z[i]))
        i = j + 1
    return out


# ---------------- 1. base ----------------
def render_base(work: Path, D, grade_filter, plan, layout, cut_points, log=print):
    s, W, H, FPS = _cfg()
    g = [f"[0:v]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1,{grade_filter}"]
    T = f"(in/{FPS})"
    zt = zoom_timeline(D, FPS, cut_points, plan if s["zoom_punches"] else {"overlays": plan.get("overlays", [])},
                       s["jumpcut_reframe"])
    shakes = [o["start"] for o in plan.get("overlays", []) if o["type"] == "big_word"]
    if zt or shakes:
        terms = [f"{z - 1:.3f}*between({T},{a},{b})" for a, b, z in zt]
        terms += [f"0.06*between({T},{a},{a + 0.4})" for a in shakes]
        fx, fy = layout["focus"]["x"], layout["focus"]["y"]
        sx = "+".join(f"16*sin(in*2.9)*between({T},{a},{a + 0.35})" for a in shakes) or "0"
        sy = "+".join(f"10*cos(in*3.7)*between({T},{a},{a + 0.35})" for a in shakes) or "0"
        g.append(f"zoompan=z='1+{'+'.join(terms)}':x='{fx}-{fx}/zoom+{sx}':y='{fy}-{fy}/zoom+{sy}'"
                 f":d=1:s={W}x{H}:fps={FPS}")
    if s["vignette"]:
        g.append("vignette=angle=PI/5:mode=forward")
    if s["film_grain"]:
        g.append("noise=alls=4:allf=t")
    gf = work / "base_graph.txt"

    def build(enc, pix):
        gf.write_text(",".join(g) + f",format={pix}[v]", encoding="utf-8")
        return ["-i", "cut.mp4", *ff.graph_args(gf), "-map", "[v]", "-an", "-t", D, *enc, "-r", FPS, "base.mp4"]
    log(f"Base: grade + {len(zt)} framing changes + {len(shakes)} shakes")
    ff.run_encode(build, cwd=work, log=log, intermediate=True, duration=D, label="base")


# ---------------- 2. graphics ----------------
def _fit(o, zone):
    w, h = o.get("w", 960), o.get("h", 600)
    f = min(1.0, zone["w"] / w, zone["h"] / h)
    return f, int(w * f), int(h * f)


def render_graphics(work: Path, D, plan, layout, screen: Path | None, log=print):
    s, W, H, FPS = _cfg()
    zone = layout["gfx"]
    inputs, g, idx, cur = ["-i", "base.mp4"], [], 1, "0:v"
    dims = []
    for k, o in enumerate(plan.get("overlays", [])):
        S, E = o["start"], o["end"]
        dur = round(E - S, 3)
        if o["type"] == "screen":
            if not screen:
                continue
            inputs += ["-ss", o.get("screen_from", 0), "-t", dur, "-i", str(screen)]
            g.append(f"[{idx}:v]fps={FPS},scale={zone['w'] - 16}:{max(200, zone['h'] - 16)}:"
                     f"force_original_aspect_ratio=decrease,pad=iw+16:ih+16:8:8:color=0xFFD23F,format=rgba,"
                     f"fade=t=in:st=0:d=0.2:alpha=1,setpts=PTS-STARTPTS+{S}/TB[o{k}]")
            y = f"{zone['y']}+({zone['h']}-h)/2+60*max(0,1-(t-{S})/0.25)"
            dims.append((S, E))
        elif o.get("seq"):
            f, w, h = _fit(o, zone)
            if o["type"] == "big_word":
                f = min(1.0, (W - 40) / o.get("w", W))
                w, h = int(o.get("w", W) * f), int(o.get("h", 300) * f)
            inputs += ["-framerate", FPS, "-start_number", 0, "-i", o["seq"]]
            sc = f",scale={max(2, w)}:{max(2, h)}" if f < 0.999 else ""
            g.append(f"[{idx}:v]format=rgba{sc},tpad=stop_mode=clone:stop_duration={dur},trim=duration={dur},"
                     f"fade=t=out:st={max(0, dur - 0.18):.2f}:d=0.18:alpha=1,setpts=PTS-STARTPTS+{S}/TB[o{k}]")
            y = f"{zone['y']}+({zone['h']}-h)/2"
            if o["type"] in GFX_TYPES:
                dims.append((S, E))
        else:
            continue
        g.append(f"[{cur}][o{k}]overlay=x=(W-w)/2:y='{y}':enable='between(t,{S},{E})':eof_action=pass[v{k}]")
        cur, idx = f"v{k}", idx + 1
    # icons: face ke side slots me
    for k, ic in enumerate(plan.get("icons", [])):
        if not ic.get("seq"):
            continue
        slot = layout["icon_slots"][k % len(layout["icon_slots"])]
        S, E = ic["start"], ic["end"]
        dur = round(E - S, 3)
        inputs += ["-framerate", FPS, "-start_number", 0, "-i", ic["seq"]]
        g.append(f"[{idx}:v]format=rgba,tpad=stop_mode=clone:stop_duration={dur},trim=duration={dur},"
                 f"fade=t=out:st={max(0, dur - 0.15):.2f}:d=0.15:alpha=1,setpts=PTS-STARTPTS+{S}/TB[i{k}]")
        g.append(f"[{cur}][i{k}]overlay=x={slot['x'] - 20}:y='{slot['y'] - 20}+8*sin((t-{S})*5)'"
                 f":enable='between(t,{S},{E})':eof_action=pass[iv{k}]")
        cur, idx = f"iv{k}", idx + 1
    # focus dim: graphics ke peeche background halka dark
    if s["focus_dim"] and dims:
        en = "+".join(f"between(t,{a + 0.1},{b - 0.1})" for a, b in dims)
        g.insert(0, f"color=c=black@0.25:s={W}x{H}:r={FPS}:d={D}[dimsrc]")
        g.insert(1, f"[0:v][dimsrc]overlay=enable='{en}':shortest=1[dimmed]")
        g = [x.replace("[0:v]", "[dimmed]") if i > 1 else x for i, x in enumerate(g)]
        cur = "dimmed" if cur == "0:v" else cur
    # white flash on big words
    for i, a in enumerate(o["start"] for o in plan.get("overlays", []) if o["type"] == "big_word"):
        g.append(f"color=c=white:s={W}x{H}:r={FPS}:d=0.2,format=rgba,fade=t=out:st=0:d=0.2:alpha=1,"
                 f"setpts=PTS+{a}/TB[fl{i}]")
        g.append(f"[{cur}][fl{i}]overlay=enable='between(t,{a},{a + 0.2})':eof_action=pass[f{i}]")
        cur = f"f{i}"
    gf = work / "gfx_graph.txt"

    def build(enc, pix):
        graph = ";".join(g + [f"[{cur}]format={pix}[vout]"]) if g else f"[0:v]format={pix}[vout]"
        gf.write_text(graph, encoding="utf-8")
        return [*inputs, *ff.graph_args(gf), "-map", "[vout]", "-an", "-t", D, *enc, "-r", FPS, "gfx.mp4"]
    log(f"Graphics: {len(plan.get('overlays', []))} overlays, {len(plan.get('icons', []))} icons")
    ff.run_encode(build, cwd=work, log=log, intermediate=True, duration=D, label="graphics")


# ---------------- 3. captions + bars (final quality) ----------------
def _handle_png(text, path):
    f = font("bold", 34)
    w = int(ImageDraw.Draw(Image.new("RGBA", (1, 1))).textlength(text, font=f)) + 40
    im = Image.new("RGBA", (w, 56), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([0, 0, w - 1, 55], 28, fill=(0, 0, 0, 110))
    d.text((20, 8), text, font=f, fill=(255, 255, 255, 220))
    im.save(path)


def render_captions(work: Path, D, log=print):
    s, W, H, FPS = _cfg()
    inputs, g, cur = ["-i", "gfx.mp4"], [], "0:v"
    if s["progress_bar"]:
        g.append(f"color=c=0xFFD23F:s={W}x12:r={FPS}:d={D}[bar]")
        g.append(f"[{cur}][bar]overlay=x='-w+W*t/{D}':y=0:shortest=1[pb]")
        cur = "pb"
    if s["brand_handle"]:
        _handle_png(s["brand_handle"], work / "handle.png")
        inputs += ["-framerate", FPS, "-loop", 1, "-t", D, "-i", "handle.png"]
        g.append(f"[{cur}][1:v]overlay=x=W-w-36:y=40:eof_action=pass[hd]")
        cur = "hd"
    gf = work / "cap_graph.txt"

    def build(enc, pix):
        gf.write_text(";".join(g + [f"[{cur}]subtitles=captions.ass,format={pix}[vout]"]), encoding="utf-8")
        return [*inputs, *ff.graph_args(gf), "-map", "[vout]", "-an", "-t", D, *enc, "-r", FPS, "video.mp4"]
    ff.run_encode(build, cwd=work, log=log, intermediate=False, duration=D, label="captions")


# ---------------- 4. audio ----------------
def mix_audio(work: Path, D, plan, log=print):
    s = settings()
    events = []
    for o in plan.get("overlays", []):
        if o["type"] == "screen":
            events.append((o["start"], "whoosh"))
        events += [(o["start"] + rt, n) for rt, n in o.get("events", [])]
    for ic in plan.get("icons", []):
        events += [(ic["start"] + rt, n) for rt, n in ic.get("events", [])]
    events = [(round(max(0.0, t), 3), n) for t, n in events if t < D - 0.1]
    inputs = ["-i", "cut.mp4", "-stream_loop", -1, "-i", str(sounds.music())]
    g = ["[0:a]aresample=48000,aformat=channel_layouts=mono,asplit=2[va][vb]",
         f"[1:a]aresample=48000,aformat=channel_layouts=mono,volume={float(s['music_volume']):.3f}[mus]",
         "[mus][va]sidechaincompress=threshold=0.02:ratio=10:attack=15:release=350[duck]"]
    mix, idx, by = ["[vb]", "[duck]"], 2, {}
    for t, n in events:
        by.setdefault(n, []).append(t)
    for n, times in by.items():
        inputs += ["-i", str(sounds.sfx(n))]
        g.append(f"[{idx}:a]aresample=48000,aformat=channel_layouts=mono,volume={SFX_VOL.get(n, 0.35)},"
                 f"asplit={len(times)}" + "".join(f"[{n}{i}]" for i in range(len(times))))
        for i, t in enumerate(times):
            g.append(f"[{n}{i}]adelay=delays={int(t * 1000)}:all=1[{n}d{i}]")
            mix.append(f"[{n}d{i}]")
        idx += 1
    g.append("".join(mix) + f"amix=inputs={len(mix)}:duration=first:normalize=0,"
             f"alimiter=limit=0.95,afade=t=out:st={max(0, D - 0.4):.2f}:d=0.4[aout]")
    gf = work / "audio_graph.txt"
    gf.write_text(";".join(g), encoding="utf-8")
    log(f"Audio: voice + music + {len(events)} sound effects")
    ff.run_progress([*inputs, *ff.graph_args(gf), "-map", "[aout]", "-t", D, "-c:a", "aac", "-b:a", "192k",
                     "audio.m4a"], cwd=work, duration=D, log=log, label="audio")


# ---------------- 5. mux ----------------
def mux(work: Path, log=print):
    ff.run(["-i", "video.mp4", "-i", "audio.m4a", "-map", "0:v:0", "-map", "1:a:0", "-c", "copy",
            "-shortest", "-movflags", "+faststart", "final.mp4"], cwd=work)
