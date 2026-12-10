"""Layout Agent: video ke frames fetch karke face dhoondta hai (OpenCV, CPU) aur decide karta hai:
- captions kahan aayenge (chin ke neeche ya upar)
- graphics (cards / diagrams / big words) kis zone me aayenge (face ko kabhi cover nahi karenge)
- icons ke slots (face ke left/right)
- zoom ka center (face)
Face na mile to Gemini vision se poochta hai. Preview image (layout_preview.jpg) UI me dikhti hai."""
import statistics
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw
from ..config import settings
from ..llm import ask, note

_say = note
from ..media import ff

TOP_SAFE = 110       # upar: progress bar + handle
BOTTOM_SAFE = 380    # neeche: Instagram ka caption/buttons area
CAP_H = 160


def _frames(video: Path, duration: float, work: Path, n=10):
    out = []
    d = work / "layout_frames"
    d.mkdir(exist_ok=True)
    for i in range(n):
        t = round(duration * (i + 0.5) / n, 2)
        p = d / f"f{i:02d}.jpg"
        try:
            ff.run(["-ss", t, "-i", video, "-frames:v", "1", "-q:v", "3", p])
            out.append(p)
        except ff.FFError:
            pass
    return out


def _cascade(name):
    import cv2
    if not hasattr(cv2, "CascadeClassifier"):
        return None
    from ..config import ROOT
    for base in (str(ROOT / "assets" / "models") + "/", getattr(getattr(cv2, "data", None), "haarcascades", "")):
        c = cv2.CascadeClassifier(base + name)
        if not c.empty():
            return c
    return None


def _detect(paths):
    import cv2
    casc = _cascade("haarcascade_frontalface_default.xml")
    prof = _cascade("haarcascade_profileface.xml")
    if casc is None:
        _say("Layout: OpenCV face detector available nahi (setup.bat dobara chalao), fallback use hoga")
        return []
    boxes = []
    for p in paths:
        img = cv2.imread(str(p))
        if img is None:
            continue
        small = cv2.resize(img, (img.shape[1] // 2, img.shape[0] // 2))
        gray = cv2.equalizeHist(cv2.cvtColor(small, cv2.COLOR_BGR2GRAY))
        f = casc.detectMultiScale(gray, 1.1, 5, minSize=(50, 50))
        if len(f) == 0 and prof is not None:
            f = prof.detectMultiScale(gray, 1.1, 5, minSize=(50, 50))
        if len(f):
            x, y, w, h = max(f, key=lambda b: b[2] * b[3])
            boxes.append([int(x * 2), int(y * 2), int(w * 2), int(h * 2)])
    return boxes


def _vision_face(paths, W, H):
    imgs = [Path(p).read_bytes() for p in paths[:2]]
    r = ask("Find the main person's face in these video frames (same video). Return ONLY JSON "
            '{"x": left, "y": top, "w": width, "h": height} as fractions 0-1 of the frame, '
            'or {"none": true} if no face.', json_mode=True, lite=True, images=imgs, budget=45)
    if r.get("none"):
        return None
    return [int(float(r["x"]) * W), int(float(r["y"]) * H), int(float(r["w"]) * W), int(float(r["h"]) * H)]


def plan_layout(video: Path, duration: float, work: Path, log=None) -> dict:
    global _say
    _say = (lambda m: (note(m), log(m))) if log else note
    s = settings()
    W, H = int(s["width"]), int(s["height"])
    paths = _frames(video, duration, work)
    try:
        boxes = _detect(paths) if paths else []
    except Exception as e:                      # OpenCV masla kabhi poora step fail na kare
        _say(f"Layout: OpenCV face detection nahi chali ({str(e)[:80]}), AI vision try kar raha hoon")
        boxes = []
    source = "opencv"
    _say(f"Layout: OpenCV ne {len(boxes)}/{len(paths)} frames me face pakra")
    if len(boxes) < max(2, len(paths) // 4):
        source = "gemini-vision"
        try:
            vb = _vision_face(paths, W, H) if paths else None
            boxes = [vb] if vb else []
        except Exception as e:
            _say(f"Layout: vision fallback fail: {str(e)[:100]}")
            boxes = []
    if boxes:
        x = int(statistics.median(b[0] for b in boxes))
        y = int(statistics.median(b[1] for b in boxes))
        w = int(statistics.median(b[2] for b in boxes))
        h = int(statistics.median(b[3] for b in boxes))
        jitter = int(np.std([b[1] for b in boxes])) if len(boxes) > 2 else 0
    else:
        source = "default"
        w, h = int(W * 0.36), int(W * 0.42)
        x, y, jitter = (W - w) // 2, int(H * 0.22), 0
    face = {"x": x, "y": y, "w": w, "h": h}
    # head zone = face + baal + thodi + movement margin
    m = min(80, jitter)
    head = {"top": max(0, int(y - 0.45 * h - m)), "bottom": min(H, int(y + h * 1.25 + m)),
            "left": max(0, int(x - 0.2 * w)), "right": min(W, int(x + w * 1.2))}
    free_top = head["top"] - 30 - TOP_SAFE
    free_bot = (H - BOTTOM_SAFE) - (head["bottom"] + 30)
    opts = {
        "A": free_bot - CAP_H,                              # captions chin ke neeche, graphics un ke neeche
        "B": free_top if free_bot >= CAP_H else -1,         # captions neeche, graphics upar
        "C": free_bot if free_top >= CAP_H else -1,         # captions upar, graphics neeche
    }
    choice = max(opts, key=opts.get)
    cap_under = head["bottom"] + 30 + CAP_H // 2
    if choice == "A":
        caption_y = cap_under
        gz = (head["bottom"] + 30 + CAP_H, H - BOTTOM_SAFE)
    elif choice == "B":
        caption_y = cap_under
        gz = (TOP_SAFE, head["top"] - 30)
    else:
        caption_y = TOP_SAFE + CAP_H // 2 + 10
        gz = (head["bottom"] + 30, H - BOTTOM_SAFE)
    if gz[1] - gz[0] < 260:           # face bohat bara (close-up): graphics chest pe, face ke neeche
        gz = (max(head["bottom"] - 40, H // 2), H - BOTTOM_SAFE)
        caption_y = min(caption_y, gz[0] - 40) if choice != "C" else caption_y
    caption_y = int(min(max(caption_y, TOP_SAFE + 80), H - BOTTOM_SAFE - 60))
    gfx = {"x": 40, "y": int(gz[0]), "w": W - 80, "h": int(gz[1] - gz[0])}
    icon_size = 210
    cy = int(y + h * 0.35)
    slots = []
    if head["left"] - icon_size - 20 >= 15:
        slots.append({"x": int(head["left"] - icon_size - 20), "y": cy - icon_size // 2})
    if W - head["right"] - icon_size - 20 >= 15:
        slots.append({"x": int(head["right"] + 20), "y": cy - icon_size // 2})
    if not slots:  # side me jagah nahi -> graphics zone ke corners
        slots = [{"x": gfx["x"] + 10, "y": gfx["y"] + 10},
                 {"x": gfx["x"] + gfx["w"] - icon_size - 10, "y": gfx["y"] + 10}]
    layout = {"source": source, "face": face, "head": head, "focus": {"x": x + w // 2, "y": y + h // 2},
              "caption_y": caption_y, "gfx": gfx, "icon_size": icon_size, "icon_slots": slots,
              "option": choice}
    if paths:
        _preview(paths[len(paths) // 2], layout, work / "layout_preview.jpg")
    _say(f"Layout: face {source}, captions y={caption_y}, graphics zone y={gfx['y']}..{gfx['y'] + gfx['h']}")
    return layout


def _preview(frame, L, out):
    im = Image.open(frame).convert("RGB")
    d = ImageDraw.Draw(im, "RGBA")
    f, hd, g = L["face"], L["head"], L["gfx"]
    d.rectangle([hd["left"], hd["top"], hd["right"], hd["bottom"]], outline=(255, 80, 80), width=6)
    d.rectangle([f["x"], f["y"], f["x"] + f["w"], f["y"] + f["h"]], outline=(255, 160, 160), width=3)
    d.rectangle([g["x"], g["y"], g["x"] + g["w"], g["y"] + g["h"]], fill=(31, 138, 126, 90),
                outline=(31, 200, 170), width=6)
    cy = L["caption_y"]
    d.rectangle([60, cy - 60, im.width - 60, cy + 60], fill=(255, 210, 63, 110), outline=(255, 210, 63), width=5)
    for sl in L["icon_slots"]:
        d.rectangle([sl["x"], sl["y"], sl["x"] + L["icon_size"], sl["y"] + L["icon_size"]],
                    outline=(90, 150, 255), width=6)
    im.thumbnail((540, 960))
    im.save(out, quality=85)
