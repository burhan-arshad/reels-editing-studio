"""FastAPI server: UI + REST API. Run: python -m uvicorn studio.server:app --port 8765"""
import asyncio, json, shutil, threading, time, uuid
from datetime import datetime
from pathlib import Path
from fastapi import FastAPI, HTTPException, UploadFile, File, Form, Body
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from . import db, pipeline
from .config import public_settings, save_settings, day_dir, settings
from .llm import ACTIVITY, note
from .agents import planner, scriptwriter
from .media import ff
from .publish import youtube, instagram

WEB = Path(__file__).parent / "web"
app = FastAPI(title="Reels Studio")
db.init()
pipeline.start_background()


def _err(e):
    raise HTTPException(400, str(e)[:800])


@app.get("/")
def index():
    return FileResponse(WEB / "index.html")


app.mount("/web", StaticFiles(directory=WEB), name="web")


# ---------- settings / health ----------
@app.get("/api/settings")
def get_settings():
    return public_settings()


@app.post("/api/settings")
def set_settings(data: dict = Body(...)):
    save_settings(data)
    ff.major_version.cache_clear()
    ff.qsv_available.cache_clear()
    return public_settings()


@app.get("/api/health")
def health():
    out = {"ffmpeg": False, "libass": False, "youtube": youtube.is_connected(),
           "gemini_key": bool(settings()["gemini_api_key"]), "groq_key": bool(settings()["groq_api_key"])}
    try:
        fp = settings()["ffmpeg_path"]
        out["ffmpeg"] = shutil.which(fp) is not None or Path(fp).exists()
        out["libass"] = ff.has_filter("subtitles")
        out["gpu_encoder"] = ff.qsv_available()
    except Exception:
        pass
    return out


@app.get("/api/llm/test")
async def llm_test():
    from .llm import diagnose
    return await asyncio.to_thread(diagnose)


@app.get("/api/integrations/test")
async def integrations_test():
    return await asyncio.to_thread(_test_integrations)


def _test_integrations():
    import httpx
    from .config import ROOT
    s = settings()
    out = {}

    def check(name, fn):
        try:
            out[name] = {"ok": True, "detail": fn()}
        except Exception as e:
            out[name] = {"ok": False, "detail": str(e)[:160]}

    def groq():
        if not s["groq_api_key"]:
            raise RuntimeError("Groq key nahi (ASR + LLM dono ke liye)")
        from .llm import groq_models
        ms = groq_models()
        return f"OK, {len(ms)} models; ASR: {s['groq_asr_model']}"

    def freesound():
        if not s["freesound_api_key"]:
            raise RuntimeError("key nahi (optional) — built-in soft sounds use hongi")
        from .integrations import freesound as fs
        r = fs._search("whoosh", s["freesound_api_key"])
        return f"OK, {len(r)} CC0 results"

    def iconify():
        r = httpx.get("https://api.iconify.design/search", params={"query": "brain", "limit": 3}, timeout=15)
        r.raise_for_status()
        return f"OK: {', '.join(r.json().get('icons', [])[:3])}"

    def rnnoise():
        if not (ROOT / "assets" / "models" / "bd.rnnn").exists():
            raise RuntimeError("model file missing")
        return "OK (arnndn)"

    def vad():
        from faster_whisper.vad import get_speech_timestamps  # noqa
        return "OK (Silero VAD)"

    def opencv():
        import cv2
        if not hasattr(cv2, "CascadeClassifier"):
            raise RuntimeError(f"OpenCV {cv2.__version__} me face detector nahi, setup.bat chalao")
        return f"OK {cv2.__version__}"

    for n, f in [("Groq (ASR+LLM)", groq), ("Freesound SFX", freesound), ("Iconify icons", iconify),
                 ("RNNoise denoise", rnnoise), ("Silero VAD (trim)", vad), ("OpenCV face", opencv)]:
        check(n, f)
    return out


@app.post("/api/youtube/connect")
async def yt_connect():
    try:
        await asyncio.to_thread(youtube.connect)
        return {"ok": True}
    except Exception as e:
        _err(e)


@app.get("/api/instagram/check")
async def ig_check():
    try:
        return {"username": await asyncio.to_thread(instagram.check)}
    except Exception as e:
        _err(e)


# ---------- series ----------
@app.get("/api/series")
def list_series():
    rows = db.q("SELECT id, topic, title, created FROM series ORDER BY id DESC")
    for r in rows:
        r["counts"] = db.q1("SELECT COUNT(*) n, SUM(status='published') pub FROM days WHERE series_id=?", (r["id"],))
    return rows


# ---------- background jobs (LLM kaam request ko block nahi karta) ----------
JOBS = {}


def _start_job(kind, fn):
    jid = uuid.uuid4().hex[:10]
    JOBS[jid] = {"id": jid, "kind": kind, "status": "running", "result": None, "error": None,
                 "started": time.time()}

    def runner():
        try:
            JOBS[jid]["result"] = fn()
            JOBS[jid]["status"] = "done"
        except Exception as e:
            JOBS[jid]["status"], JOBS[jid]["error"] = "failed", str(e)[:1500]
            note(f"{kind} fail: {str(e)[:200]}")
    threading.Thread(target=runner, daemon=True).start()
    return JOBS[jid]


@app.get("/api/jobs/{jid}")
def job_status(jid: str):
    j = JOBS.get(jid)
    if not j:
        raise HTTPException(404, "Job nahi mila (app restart hui?)")
    return {**j, "elapsed": int(time.time() - j["started"]), "activity": list(ACTIVITY)[-8:]}


@app.get("/api/activity")
def activity():
    return list(ACTIVITY)[-30:]


@app.post("/api/series")
def create_series(data: dict = Body(...)):
    topic = (data.get("topic") or "").strip()
    if not topic:
        _err("Topic do")
    days, level, notes = int(data.get("days") or 0), data.get("level", "beginner"), data.get("notes", "")

    def work():
        note(f"Planner agent: '{topic}' ki series plan ho rahi hai")
        plan = planner.plan_series(topic, days, level, notes)
        sid = _save_series(topic, level, plan)
        note(f"Series ready: {len(plan['days'])} days")
        return {"series_id": sid}
    return _start_job("series", work)


def _save_series(topic, level, plan):
    sid = db.insert("series", topic=topic, level=level,
                    title=plan.get("series_title", topic), plan=plan,
                    created=datetime.now().isoformat(timespec="seconds"))
    for d in plan["days"]:
        db.insert("days", series_id=sid, day_no=d["day"], title=d.get("title", f"Day {d['day']}"),
                  mode=d["mode"], plan=d, status="planned")
    return sid


@app.get("/api/series/{sid}")
def get_series(sid: int):
    s = db.get_series(sid)
    if not s:
        raise HTTPException(404)
    return s


@app.delete("/api/series/{sid}")
def delete_series(sid: int):
    for d in db.q("SELECT id FROM days WHERE series_id=?", (sid,)):
        shutil.rmtree(day_dir(d["id"]), ignore_errors=True)
    db.execute("DELETE FROM days WHERE series_id=?", (sid,))
    db.execute("DELETE FROM series WHERE id=?", (sid,))
    return {"ok": True}


# ---------- days ----------
@app.get("/api/days/{day_id}")
def get_day(day_id: int):
    d = db.get_day(day_id)
    if not d:
        raise HTTPException(404)
    w = day_dir(day_id)
    d["log"] = pipeline.read_log(day_id)
    d["has_final"] = (w / "final.mp4").exists()
    d["has_thumb"] = (w / "thumbnail.jpg").exists()
    d["steps"] = pipeline.STEPS
    d["step_labels"] = pipeline.STEP_LABELS
    for key, fn in (("trim", "trim.json"), ("plan_out", "plan.json")):
        f = w / fn
        d[key] = json.loads(f.read_text("utf-8")) if f.exists() else None
    sp = w / "spoken_script.txt"
    d["spoken"] = sp.read_text("utf-8") if sp.exists() else ""
    d["has_grade"] = (w / "grade_compare.jpg").exists()
    d["has_layout"] = (w / "layout_preview.jpg").exists()
    d["has_captions"] = (w / "chunks.json").exists()
    return d


@app.get("/api/days/{day_id}/captions")
def get_caps(day_id: int):
    return pipeline.get_captions(day_id)


@app.put("/api/days/{day_id}/captions/fulltext")
def put_caps_text(day_id: int, data: dict = Body(...)):
    try:
        pipeline.set_caption_text(day_id, data.get("text", ""))
    except Exception as e:
        _err(e)
    return {"ok": True}


@app.put("/api/days/{day_id}/captions")
def put_caps(day_id: int, data: dict = Body(...)):
    pipeline.save_captions(day_id, data.get("texts", []))
    return {"ok": True}


@app.put("/api/days/{day_id}/plan")
def update_plan(day_id: int, data: dict = Body(...)):
    d = db.get_day(day_id)
    plan = {**(d.get("plan") or {}), **data}
    mode = "explain+demo" if "demo" in str(plan.get("mode", d["mode"])) else "explain"
    db.update("days", day_id, plan=plan, title=plan.get("title", d["title"]), mode=mode)
    return db.get_day(day_id)


@app.post("/api/days/{day_id}/script")
def gen_script(day_id: int):
    d = db.get_day(day_id)
    s = db.get_series(d["series_id"])
    titles = {x["day_no"]: x["title"] for x in s["days"]}

    def work():
        note(f"Script agent: Day {d['day_no']} likh raha hai")
        script = scriptwriter.write_script(s["title"], d, len(s["days"]),
                                           titles.get(d["day_no"] - 1, ""), titles.get(d["day_no"] + 1, ""))
        status = d["status"] if d["status"] not in ("planned",) else "scripted"
        db.update("days", day_id, script=script, status=status)
        note("Script ready")
        return {"day_id": day_id}
    return _start_job("script", work)


@app.put("/api/days/{day_id}/script")
def save_script(day_id: int, data: dict = Body(...)):
    d = db.get_day(day_id)
    script = {**(d.get("script") or {}), **data}
    db.update("days", day_id, script=script)
    return {"ok": True}


@app.post("/api/days/{day_id}/upload")
async def upload(day_id: int, kind: str = Form("main"), file: UploadFile = File(...)):
    d = db.get_day(day_id)
    if not d:
        raise HTTPException(404)
    ext = Path(file.filename or "v.mp4").suffix.lower() or ".mp4"
    dest = day_dir(day_id) / f"raw_{kind}{ext}"
    with open(dest, "wb") as f:
        while chunk := await file.read(4 * 1024 * 1024):
            f.write(chunk)
    try:
        info = ff.probe(dest)
    except Exception as e:
        dest.unlink(missing_ok=True)
        _err(f"Video read nahi hui: {e}")
    if kind == "main":
        db.update("days", day_id, raw_main=str(dest), status="recorded", edit_state=None)
    else:
        db.update("days", day_id, raw_screen=str(dest))
    return {"ok": True, "info": info}


@app.delete("/api/days/{day_id}/screen")
def remove_screen(day_id: int):
    d = db.get_day(day_id)
    if d.get("raw_screen"):
        Path(d["raw_screen"]).unlink(missing_ok=True)
    db.update("days", day_id, raw_screen=None)
    return {"ok": True}


@app.post("/api/days/{day_id}/edit")
def start_edit(day_id: int, data: dict = Body(default={})):
    d = db.get_day(day_id)
    if not d.get("raw_main"):
        _err("Pehle recording upload karo")
    ok = pipeline.enqueue("edit", day_id, data.get("from_step"))
    return {"queued": ok}


@app.post("/api/days/{day_id}/reset")
def reset_edit(day_id: int):
    pipeline.delete_outputs(day_id)
    return {"ok": True}


@app.put("/api/days/{day_id}/meta")
def save_meta(day_id: int, data: dict = Body(...)):
    db.update("days", day_id, meta=data)
    return {"ok": True}


@app.post("/api/days/{day_id}/approve")
def approve(day_id: int, data: dict = Body(...)):
    platforms = [p for p in data.get("platforms", []) if p in ("youtube", "instagram")]
    if not platforms:
        _err("Kam az kam ek platform chuno")
    try:
        pipeline.approve(day_id, platforms, data.get("when") or None)
    except Exception as e:
        _err(e)
    return db.get_day(day_id)


@app.post("/api/days/{day_id}/publish-retry")
def publish_retry(day_id: int):
    pipeline.retry_publish(day_id)
    return {"ok": True}


@app.get("/media/{day_id}/{name}")
def media(day_id: int, name: str):
    if name not in ("final.mp4", "thumbnail.jpg", "cut.mp4", "layout_preview.jpg", "grade_compare.jpg"):
        raise HTTPException(404)
    p = day_dir(day_id) / name
    if not p.exists():
        raise HTTPException(404)
    return FileResponse(p, headers={"Cache-Control": "no-store"})
