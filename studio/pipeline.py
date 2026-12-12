"""Supervisor / Orchestrator.
- Edit job: 12 steps, har step ka checkpoint (fail ho to usi step se retry).
- Publish job: approval ke baad YouTube/Instagram, per-platform retry.
- Scheduler: scheduled posts ko waqt pe publish karta hai."""
import json, queue, threading, time, traceback, shutil
from datetime import datetime, timezone
from pathlib import Path
from . import db
from .config import settings, day_dir
from .llm import ask
from .media import ff, speech, grade, visuals, captions, render, anim
from .agents import director, writers, trimmer, captioner
from .agents import layout as layout_agent
from .publish import youtube, instagram

STEPS = ["probe", "clean_audio", "transcribe", "trim", "cut", "romanize", "layout", "grade", "direct",
         "visuals", "captions", "render_base", "render_graphics", "render_captions", "mix_audio", "mux",
         "thumbnail", "copy"]
STEP_LABELS = {
    "probe": "Video check", "clean_audio": "Voice cleanup", "transcribe": "Extract spoken script",
    "trim": "Trim agent", "cut": "Apply cuts", "romanize": "Captions (Roman Urdu)", "layout": "Face + layout",
    "grade": "Color grading", "direct": "Director + diagrams", "visuals": "Motion graphics", "captions": "Caption file",
    "render_base": "Render 1/5 base", "render_graphics": "Render 2/5 graphics",
    "render_captions": "Render 3/5 captions", "mix_audio": "Render 4/5 audio", "mux": "Render 5/5 join",
    "thumbnail": "Cover", "copy": "Titles + captions"}

_q: "queue.Queue[tuple]" = queue.Queue()
_queued: set = set()


# ---------------- helpers ----------------
def _log(day_id, msg):
    p = day_dir(day_id) / "log.txt"
    line = f"[{datetime.now().strftime('%H:%M:%S')}] {msg}"
    with open(p, "a", encoding="utf-8") as f:
        f.write(line + "\n")
    print(f"day {day_id}: {msg}")


def read_log(day_id, tail=80):
    p = day_dir(day_id) / "log.txt"
    return p.read_text(encoding="utf-8").splitlines()[-tail:] if p.exists() else []


def _jw(path: Path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")


def _jr(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _ctx(day):
    series = db.q1("SELECT title FROM series WHERE id=?", (day["series_id"],)) or {}
    p = day.get("plan") or {}
    pts = ", ".join(p.get("key_points", [])[:4])
    return f"{series.get('title', '')} - Day {day['day_no']}: {day['title']}. {pts}".strip()


def _state(day):
    return day.get("edit_state") or {"done": [], "status": "idle", "step": None, "vars": {}}


# ---------------- edit steps ----------------
def _step(name, day, st, work: Path):
    v = st["vars"]
    s = settings()
    raw = Path(day["raw_main"])
    if name == "probe":
        info = ff.probe(raw)
        if not info["has_audio"]:
            raise RuntimeError("Video me audio nahi hai")
        v["raw_duration"] = info["duration"]
        _log(day["id"], f"Video {info['width']}x{info['height']}, {info['duration']:.1f}s")
    elif name == "clean_audio":
        speech.clean_voice(raw, work / "clean.wav")
    elif name == "transcribe":
        _log(day["id"], "Video me boli gayi script extract ho rahi hai (ASR)...")
        hint = _ctx(day)
        segs = speech.transcribe(work / "clean.wav", hint)
        _jw(work / "raw_segments.json", segs)
        nw = sum(len(x["words"]) for x in segs)
        _log(day["id"], f"{len(segs)} segments, {nw} words mile")
        if nw == 0:
            raise RuntimeError("Awaaz me koi lafz nahi mila (audio check karo)")
    elif name == "trim":
        segs = _jr(work / "raw_segments.json")
        if s["cut_pauses"]:
            iv, rep = trimmer.plan(work / "clean.wav", v["raw_duration"], segs, work)
            _log(day["id"], f"Trim: {rep['original']}s -> {rep['kept']}s ({rep['pieces']} pieces, {rep['method']}, "
                            f"{len(rep['retakes_cut'])} retakes cut)")
        else:
            iv = [(0.0, v["raw_duration"])]
        v["keep"] = [list(x) for x in iv]
    elif name == "cut":
        segs = _jr(work / "raw_segments.json")
        iv = [tuple(x) for x in v.get("keep") or [(0.0, v["raw_duration"])]]
        speech.cut_video(raw, work / "clean.wav", iv, work / "cut.mp4", work, log=lambda m: _log(day["id"], m))
        _jw(work / "segments.json", speech.shift_segments(segs, iv))
        acc, pts = 0.0, []
        for a, b in iv:
            acc += b - a
            pts.append(round(acc, 3))
        v["cut_points"] = pts[:-1]
        v["duration"] = ff.probe(work / "cut.mp4")["duration"]
        _log(day["id"], f"Final length {v['duration']:.1f}s")
    elif name == "romanize":
        segs = _jr(work / "segments.json")
        words = [w for sg in segs for w in sg["words"]]
        try:
            words = captioner.romanize_words(words, _ctx(day))
        except Exception as e:      # AI fail: raw words rakho aur tumse review karwao
            _log(day["id"], f"Roman Urdu conversion fail ({str(e)[:100]}). Raw text rakha hai, captions manually theek karo")
            v["needs_caption_review"] = True
        _jw(work / "words.json", words)
        _jw(work / "chunks.json", speech.chunk_words(words, int(s["words_per_caption"])))
        (work / "spoken_script.txt").write_text(" ".join(w["w"] for w in words), encoding="utf-8")
    elif name == "layout":
        _jw(work / "layout.json", layout_agent.plan_layout(work / "cut.mp4", v["duration"], work,
                                                                            log=lambda m: _log(day["id"], m)))
    elif name == "grade":
        frames = grade.sample_frames(work / "cut.mp4", v["duration"], work / "frames")
        lay = _jr(work / "layout.json")
        avg, stats = grade.analyze(frames, lay.get("face"))
        v["grade_filter"] = grade.build_filter(avg, work)
        v["thumb_candidates"] = [[t, str(p)] for t, p in grade.best_frames(frames, stats)]
        fl = f", face={avg['face']:.2f}" if avg.get("face") else ""
        _log(day["id"], f"Grade [{s['grade_look']} x{s['grade_strength']}]: scene luma={avg['mean']:.2f}{fl}, "
                        f"contrast={avg['std']:.2f}, saturation={avg['sat']:.2f}")
        try:
            grade.compare_image(work, v["grade_filter"], v["duration"] * 0.5, work / "grade_compare.jpg")
        except Exception as e:
            _log(day["id"], f"before/after image skip: {str(e)[:80]}")
    elif name == "direct":
        chunks = _jr(work / "chunks.json")
        screen_len = ff.probe(day["raw_screen"])["duration"] if day.get("raw_screen") else 0.0
        nxt = db.q1("SELECT title FROM days WHERE series_id=? AND day_no=?", (day["series_id"], day["day_no"] + 1))
        cta = f"Day {day['day_no'] + 1}: {nxt['title']}" if nxt else "Series complete!"
        try:
            plan = director.direct(chunks, _ctx(day), v["duration"], screen_len, cta)
        except Exception as e:      # AI na chale to bhi video bane
            _log(day["id"], f"Director AI fail ({str(e)[:100]}), boli gayi baat se simple plan bana raha hoon")
            plan = director.fallback_plan(chunks, v["duration"], screen_len, cta)
        _jw(work / "plan.json", plan)
        kinds = {}
        for o in plan["overlays"]:
            kinds[o["type"]] = kinds.get(o["type"], 0) + 1
        _log(day["id"], "Graphics: " + ", ".join(f"{k}×{n}" for k, n in kinds.items()))
    elif name == "visuals":
        plan = _jr(work / "plan.json")
        lay = _jr(work / "layout.json")
        shutil.rmtree(work / "cards", ignore_errors=True)
        for i, o in enumerate(plan["overlays"]):
            if o["type"] != "screen":
                r = anim.render_animated(o, work / "cards" / f"ov_{i:02d}", int(s["fps"]),
                                         zone=(lay["gfx"]["w"], lay["gfx"]["h"]))
                o.update(seq=f"cards/ov_{i:02d}/%04d.png", events=r["events"], w=r["w"], h=r["h"])
        for i, ic in enumerate(plan.get("icons", [])):
            ic["size"] = lay["icon_size"]
            r = anim.render_animated(ic, work / "cards" / f"ic_{i:02d}", int(s["fps"]))
            ic.update(seq=f"cards/ic_{i:02d}/%04d.png", events=r["events"], w=r["w"], h=r["h"])
        render.assign_icon_slots(plan, lay, int(s["width"]), int(s["height"]), log=lambda m: _log(day["id"], m))
        _jw(work / "plan.json", plan)
        _log(day["id"], f"{len(plan['overlays'])} animated graphics + {len(plan.get('icons', []))} icons ready")
    elif name == "captions":
        plan, lay = _jr(work / "plan.json"), _jr(work / "layout.json")
        hide = [(o["start"], o["end"]) for o in plan["overlays"] if o["type"] == "big_word"]
        captions.build_ass(_jr(work / "chunks.json"), work / "captions.ass", int(s["width"]), int(s["height"]),
                           caption_y=lay["caption_y"], hide=hide)
    elif name == "render_base":
        render.render_base(work, v["duration"], v["grade_filter"], _jr(work / "plan.json"),
                           _jr(work / "layout.json"), v.get("cut_points", []), log=lambda m: _log(day["id"], m))
    elif name == "render_graphics":
        screen = Path(day["raw_screen"]) if day.get("raw_screen") else None
        render.render_graphics(work, v["duration"], _jr(work / "plan.json"), _jr(work / "layout.json"), screen,
                               log=lambda m: _log(day["id"], m))
    elif name == "render_captions":
        render.render_captions(work, v["duration"], log=lambda m: _log(day["id"], m))
    elif name == "mix_audio":
        render.mix_audio(work, v["duration"], _jr(work / "plan.json"), log=lambda m: _log(day["id"], m))
    elif name == "mux":
        render.mux(work, log=lambda m: _log(day["id"], m))
    elif name == "thumbnail":
        cands = v.get("thumb_candidates") or [[1.0, ""]]
        best = 0
        if s["use_vision_thumbnail"] and len(cands) > 1:
            try:
                imgs = [Path(p).read_bytes() for _, p in cands]
                r = ask("These are frames of a talking-head reel. Pick the best cover frame "
                        "(eyes open, expressive face, sharp, not mid-blink). Return JSON {\"best\": index}",
                        json_mode=True, lite=True, images=imgs)
                best = min(max(int(r.get("best", 0)), 0), len(cands) - 1)
            except Exception as e:
                _log(day["id"], f"Vision thumbnail skip: {str(e)[:100]}")
        t = float(cands[best][0])
        v["thumb_t"] = t
        W, H = int(s["width"]), int(s["height"])
        ff.run(["-ss", t, "-i", "cut.mp4", "-frames:v", "1", "-vf",
                f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},{v['grade_filter']}",
                "-q:v", "2", "thumb_frame.jpg"], cwd=work)
        text = (day.get("plan") or {}).get("title_roman") or day["title"]
        visuals.make_thumbnail(work / "thumb_frame.jpg", text, work / "thumbnail.jpg", W, H)
    elif name == "copy":
        series = db.q1("SELECT * FROM series WHERE id=?", (day["series_id"],))
        total = db.q1("SELECT COUNT(*) n FROM days WHERE series_id=?", (day["series_id"],))["n"]
        words = " ".join(w["w"] for w in _jr(work / "words.json"))
        try:
            meta = writers.write_copy(series["title"], day, total, words, s["brand_handle"])
        except Exception as e:      # video ban chuki hai; AI na chale to simple titles, tum edit kar lena
            _log(day["id"], f"Copywriter AI fail ({str(e)[:80]}), simple title/caption bana diya, Review me edit karo")
            t = (day.get("plan") or {}).get("title_roman") or day["title"]
            meta = {"youtube": {"title": f"{t} | Day {day['day_no']}/{total} #Shorts",
                                "description": f"{day['title']}\n\nDay {day['day_no']} of {total}: {series['title']}\n"
                                               "#AI #MachineLearning #Shorts", "tags": ["AI", "machine learning", "urdu"]},
                    "instagram": {"caption": f"{t}\nDay {day['day_no']}/{total}\nSave karo aur follow karo!",
                                  "hashtags": ["#ai", "#machinelearning", "#urdu", "#reels", "#learnai"]},
                    "thumbnail_text": t[:20], "first_comment": ""}
        v["thumb_text"] = meta.get("thumbnail_text")
        db.update("days", day["id"], meta=meta)


def run_edit(day_id, from_step=None):
    day = db.get_day(day_id)
    if not day or not day.get("raw_main"):
        raise RuntimeError("Pehle recording upload karo")
    work = day_dir(day_id)
    st = _state(day)
    if from_step in STEPS:
        st["done"] = [x for x in st["done"] if STEPS.index(x) < STEPS.index(from_step)]
    elif from_step == "all":
        st = {"done": [], "status": "idle", "step": None, "vars": {}}
    st["status"] = "running"
    db.update("days", day_id, edit_state=st, status="editing", error=None)
    _log(day_id, f"Edit job start (resume from: {from_step or 'last checkpoint'})")
    retries = int(settings()["max_retries"])
    for name in STEPS:
        if name in st["done"]:
            continue
        st["step"] = name
        db.update("days", day_id, edit_state=st)
        for attempt in range(1, retries + 1):
            try:
                t0 = time.time()
                _log(day_id, f"▶ {name}")
                _step(name, db.get_day(day_id), st, work)
                st["done"].append(name)
                _log(day_id, f"✔ {name} ({time.time() - t0:.0f}s)")
                if name == "romanize" and (settings()["caption_review"] or st["vars"].pop("needs_caption_review", False)):
                    st["status"], st["step"] = "paused", None
                    db.update("days", day_id, edit_state=st, status="captions_review")
                    _log(day_id, "⏸ Captions check karo (neeche editor), phir 'Continue editing' dabao")
                    return
                db.update("days", day_id, edit_state=st)
                break
            except Exception as e:
                _log(day_id, f"✖ {name} attempt {attempt}: {str(e)[:600]}")
                if attempt == retries:
                    st["status"] = "failed"
                    db.update("days", day_id, edit_state=st, status="edit_failed",
                              error=f"{name}: {str(e)[:500]}")
                    traceback.print_exc()
                    return
                time.sleep(3 * attempt)
    st["status"], st["step"] = "done", None
    db.update("days", day_id, edit_state=st, status="review")
    _log(day_id, "✅ Video ready for review")


# ---------------- publishing ----------------
def _now():
    return datetime.now(timezone.utc)


def _parse(iso):
    if not iso:
        return None
    d = datetime.fromisoformat(iso.replace("Z", "+00:00"))
    return d if d.tzinfo else d.astimezone()  # local time ko timezone do


def approve(day_id, platforms, when_iso=None):
    day = db.get_day(day_id)
    if day["status"] not in ("review", "publish_failed", "scheduled", "published"):
        raise RuntimeError("Video abhi review state me nahi hai")
    when = _parse(when_iso)
    pub = day.get("publish") or {}
    pub["platforms"] = {p: (pub.get("platforms", {}).get(p) or {"status": "pending"}) for p in platforms}
    pub["when"] = when.astimezone(timezone.utc).isoformat() if when else None
    future = when and when > _now()
    db.update("days", day_id, publish=pub, status="scheduled" if future else "approved",
              scheduled_at=pub["when"])
    if not future:
        enqueue("publish", day_id)
    elif "youtube" in platforms and settings()["youtube_native_schedule"]:
        enqueue("publish", day_id, "youtube_native")
    _log(day_id, f"Approved for {platforms} at {pub['when'] or 'now'}")


def run_publish(day_id, mode=None):
    day = db.get_day(day_id)
    pub, meta, work = day.get("publish") or {}, day.get("meta") or {}, day_dir(day_id)
    video, thumb = work / "final.mp4", work / "thumbnail.jpg"
    st = (day.get("edit_state") or {}).get("vars", {})
    for plat, info in pub.get("platforms", {}).items():
        if info.get("status") == "done":
            continue
        if mode == "youtube_native" and plat != "youtube":
            continue
        info["attempts"] = info.get("attempts", 0) + 1
        try:
            if plat == "youtube":
                yt = meta.get("youtube", {})
                at = pub.get("when") if mode == "youtube_native" else None
                if at:
                    at = _parse(at).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
                info["id"] = youtube.upload(video, yt.get("title", day["title"]), yt.get("description", ""),
                                            yt.get("tags", []), at, thumb, log=lambda m: _log(day_id, m))
                info["url"] = f"https://youtube.com/shorts/{info['id']}"
            elif plat == "instagram":
                ig = meta.get("instagram", {})
                cap = ig.get("caption", "") + "\n\n" + " ".join(
                    h if h.startswith("#") else "#" + h for h in ig.get("hashtags", []))
                thumb_ms = int(st.get("thumb_t", 0) * 1000) if st.get("thumb_t") else None
                info["id"] = instagram.publish_reel(video, cap, thumb_ms, log=lambda m: _log(day_id, m))
            info["status"], info["error"] = "done", None
            _log(day_id, f"✅ {plat} published: {info.get('id')}")
        except Exception as e:
            info["status"], info["error"] = "failed", str(e)[:500]
            _log(day_id, f"✖ {plat} publish failed: {str(e)[:300]}")
        db.update("days", day_id, publish=pub)
    states = [i.get("status") for i in pub.get("platforms", {}).values()]
    if all(x == "done" for x in states):
        status = "published"
    elif any(x == "failed" for x in states):
        status = "publish_failed"
    else:
        status = "scheduled"
    db.update("days", day_id, status=status)


def retry_publish(day_id):
    day = db.get_day(day_id)
    pub = day.get("publish") or {}
    for info in pub.get("platforms", {}).values():
        if info.get("status") == "failed":
            info["status"] = "pending"
    db.update("days", day_id, publish=pub)
    enqueue("publish", day_id)


# ---------------- worker + scheduler ----------------
def enqueue(kind, day_id, arg=None):
    key = (kind, day_id)
    if key in _queued:
        return False
    _queued.add(key)
    if kind == "edit":
        db.update("days", day_id, status="queued")
    _q.put((kind, day_id, arg))
    return True


def _worker():
    while True:
        kind, day_id, arg = _q.get()
        try:
            if kind == "edit":
                run_edit(day_id, arg)
            elif kind == "publish":
                run_publish(day_id, arg)
        except Exception as e:
            _log(day_id, f"Job error: {e}")
            if kind == "edit":
                db.update("days", day_id, status="edit_failed", error=str(e)[:500])
        finally:
            _queued.discard((kind, day_id))


def _scheduler():
    while True:
        try:
            for d in db.q("SELECT id, publish FROM days WHERE status='scheduled'"):
                pub = d.get("publish") or {}
                when = _parse(pub.get("when"))
                pending = [p for p, i in pub.get("platforms", {}).items() if i.get("status") == "pending"]
                if pending and when and when <= _now():
                    enqueue("publish", d["id"])
        except Exception as e:
            print("scheduler:", e)
        time.sleep(30)


def start_background():
    # app band hone pe "editing" me phanse jobs ko failed mark karo taake retry ho sake
    for d in db.q("SELECT id FROM days WHERE status IN ('editing','queued')"):
        db.update("days", d["id"], status="edit_failed", error="App restart hua, Retry dabao")
    threading.Thread(target=_worker, daemon=True).start()
    threading.Thread(target=_scheduler, daemon=True).start()


def delete_outputs(day_id):
    work = day_dir(day_id)
    for p in work.iterdir():
        if not p.name.startswith("raw_"):
            shutil.rmtree(p) if p.is_dir() else p.unlink()
    db.update("days", day_id, edit_state=None, status="recorded", error=None)


# ---------------- caption editing (UI) ----------------
def get_captions(day_id):
    p = day_dir(day_id) / "chunks.json"
    return _jr(p) if p.exists() else []


def save_captions(day_id, texts):
    """UI se edited chunk texts: har chunk ke time ke andar words dobara baant do."""
    work = day_dir(day_id)
    chunks = _jr(work / "chunks.json")
    for c, t in zip(chunks, texts):
        toks = [x for x in str(t).split() if x]
        if not toks or " ".join(toks) == c["text"]:
            continue
        a, b = c["start"], c["end"]
        step = (b - a) / len(toks)
        c["words"] = [{"w": w, "start": round(a + i * step, 3), "end": round(a + (i + 1) * step, 3)}
                      for i, w in enumerate(toks)]
        c["text"] = " ".join(toks)
    _jw(work / "chunks.json", chunks)
    _log(day_id, "Captions manually edit hue")


def set_caption_text(day_id, text):
    """Manual option: poora caption text paste karo, timing video ki awaaz (whisper words) se milti hai."""
    work = day_dir(day_id)
    segs = _jr(work / "segments.json")
    ws = [w for sg in segs for w in sg["words"]]
    if not ws:
        raise RuntimeError("Speech timing nahi mili, pehle transcribe step chalao")
    pseudo = [{"start": ws[0]["start"], "end": ws[-1]["end"], "words": ws, "text": ""}]
    words = speech.roman_words(pseudo, [" ".join(str(text).split())])
    _jw(work / "words.json", words)
    _jw(work / "chunks.json", speech.chunk_words(words, int(settings()["words_per_caption"])))
    _log(day_id, f"Captions manually paste hue ({len(words)} words)")
