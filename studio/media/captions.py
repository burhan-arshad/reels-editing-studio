"""Caption Agent: Roman Urdu word-by-word captions (ASS). Bolne wala word highlight + pop hota hai."""
from pathlib import Path
from ..config import settings


def _ass_color(hex_rgb: str) -> str:
    h = hex_rgb.lstrip("#")
    r, g, b = h[0:2], h[2:4], h[4:6]
    return f"&H00{b}{g}{r}".upper()


def _ts(t: float) -> str:
    t = max(0.0, t)
    h, m = int(t // 3600), int(t % 3600 // 60)
    s = t % 60
    return f"{h}:{m:02d}:{s:05.2f}"


def _esc(w: str) -> str:
    return w.replace("\\", "").replace("{", "(").replace("}", ")")


def build_ass(chunks, out: Path, W=1080, H=1920, caption_y=None, hide=()):
    """caption_y = Layout agent ka chuna hua center. hide = (start,end) windows (big words ke waqt captions band)."""
    s = settings()
    base, hi = _ass_color(s["caption_color"]), _ass_color(s["caption_highlight"])
    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {W}
PlayResY: {H}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,{s['caption_font']},{s['caption_size']},{base},{base},&H00000000,&H64000000,-1,0,0,0,100,100,1,0,1,7,3,2,60,60,{s['caption_margin_v']},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    pos = "{\\an5\\pos(%d,%d)}" % (W // 2, caption_y) if caption_y else ""
    lines = []
    for ci, c in enumerate(chunks):
        if any(a - 0.05 < c["start"] < b for a, b in hide):
            continue
        words = c["words"]
        chunk_end = chunks[ci + 1]["start"] if ci + 1 < len(chunks) else c["end"] + 0.4
        chunk_end = min(chunk_end, c["end"] + 0.6)
        for i, w in enumerate(words):
            st = w["start"] if i else c["start"]
            en = words[i + 1]["start"] if i + 1 < len(words) else chunk_end
            if en - st < 0.05:
                continue
            parts = []
            for j, x in enumerate(words):
                txt = _esc(x["w"]).upper()
                if j == i:
                    parts.append("{\\c" + hi + "&\\fscx112\\fscy112}" + txt + "{\\c" + base + "&\\fscx100\\fscy100}")
                else:
                    parts.append(txt)
            pop = "{\\fscx88\\fscy88\\t(0,90,\\fscx100\\fscy100)}" if i == 0 else ""
            lines.append(f"Dialogue: 0,{_ts(st)},{_ts(en)},Cap,,0,0,0,,{pos}{pop}{' '.join(parts)}")
    out.write_text(head + "\n".join(lines) + "\n", encoding="utf-8")
