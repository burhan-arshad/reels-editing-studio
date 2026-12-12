"""Iconify API (free, no key): 200k+ open-source icons. Runtime pe video ke words se icon dhoondo,
brand color me SVG lo, PyMuPDF se PNG banao. Cache: assets/icon_cache. Offline/fail -> local icons.py."""
import json, re
from pathlib import Path
import httpx
from PIL import Image
from ..config import settings, ROOT

CACHE = ROOT / "assets" / "icon_cache"
API = "https://api.iconify.design"
_mem = {}


def _slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:60]


def search(query: str):
    """Best icon id ('ph:brain-fill') ya None."""
    f = CACHE / f"q_{_slug(query)}.json"
    if f.exists():
        return json.loads(f.read_text("utf-8")).get("id")
    CACHE.mkdir(parents=True, exist_ok=True)
    sets = [x.strip() for x in settings()["icon_sets"].split(",") if x.strip()]
    r = httpx.get(f"{API}/search", params={"query": query, "limit": 24, "prefixes": ",".join(sets)}, timeout=15)
    r.raise_for_status()
    icons = r.json().get("icons", [])
    def score(i):
        pre, name = i.split(":", 1)
        pen = 0 if pre == sets[0] else sets.index(pre) if pre in sets else 9
        style = 0 if name.endswith("-fill") else 1 if not re.search(r"-(bold|light|thin|duotone|outline|regular)$", name) else 2
        return (pen + style, len(name))
    best = sorted(icons, key=score)[0] if icons else None
    f.write_text(json.dumps({"id": best}), encoding="utf-8")
    return best


def render(icon_id: str, size: int, color="#16213E"):
    """PNG (RGBA) of the icon in `color`. Returns PIL image or None."""
    key = (icon_id, size, color)
    if key in _mem:
        return _mem[key]
    CACHE.mkdir(parents=True, exist_ok=True)
    f = CACHE / f"{_slug(icon_id)}_{color.lstrip('#')}.svg"
    if not f.exists():
        pre, name = icon_id.split(":", 1)
        r = httpx.get(f"{API}/{pre}/{name}.svg", params={"color": color, "height": 256}, timeout=15)
        r.raise_for_status()
        f.write_bytes(r.content)
    import pymupdf
    doc = pymupdf.open(stream=f.read_bytes(), filetype="svg")
    pg = doc[0]
    z = size / max(pg.rect.width, pg.rect.height)
    pix = pg.get_pixmap(matrix=pymupdf.Matrix(z, z), alpha=True)
    im = Image.frombytes("RGBA", (pix.width, pix.height), pix.samples)
    _mem[key] = im
    return im


def icon_for(query: str, size: int, color="#16213E"):
    """Convenience: search + render. Koi bhi masla -> None."""
    if not settings().get("use_iconify") or not query:
        return None
    try:
        iid = search(query)
        return render(iid, size, color) if iid else None
    except Exception:
        return None
