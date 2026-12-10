"""Settings: sab kuch data/settings.json me save hota hai, UI se edit hota hai."""
import json, threading
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
DAYS_DIR = DATA / "days"
SETTINGS_FILE = DATA / "settings.json"
DATA.mkdir(exist_ok=True)
DAYS_DIR.mkdir(exist_ok=True)

DEFAULTS = {
    "settings_version": 3,
    # --- LLMs ---
    "gemini_api_key": "",
    "gemini_model": "auto",            # auto = API se available flash model khud dhoondo
    "gemini_lite_model": "auto",
    "groq_api_key": "",
    "groq_model": "llama-3.3-70b-versatile",
    "groq_base_url": "https://api.groq.com/openai/v1",
    "llm_order": ["gemini", "groq"],
    "gemini_fast": True,               # thinking band: tez jawab
    "max_retries": 3,
    # --- Speech / captions ---
    "whisper_model": "small",          # small = Urdu ke liye behtar accuracy (base tez lekin galtiyan zyada)
    "whisper_beam": 1,                 # 1 = fastest
    "whisper_language": "ur",
    "caption_font": "Arial Black",
    "caption_size": 84,
    "caption_color": "#FFFFFF",
    "caption_highlight": "#FFD23F",
    "caption_margin_v": 560,           # IG UI ke upar rakhne ke liye
    "words_per_caption": 3,
    "caption_source": "speech",        # speech = jo video me bola gaya (auto) / script = script ke alfaaz se milao
    "caption_review": False,           # True = romanize ke baad ruk jao, tum captions check/edit karo phir continue
    # --- Editing ---
    "ffmpeg_path": "ffmpeg",
    "ffprobe_path": "ffprobe",
    "cut_pauses": True,
    "max_pause": 0.45,
    "denoise_strength": 12,            # afftdn noise reduction (dB)
    "zoom_punches": True,
    "progress_bar": True,
    "music_dir": str(ROOT / "assets" / "music"),
    "sfx_dir": str(ROOT / "assets" / "sfx"),
    "music_volume": 0.14,
    "grade_look": "cinematic",         # cinematic / warm / moody / clean / none
    "vignette": True,
    "film_grain": True,
    "focus_dim": True,                 # graphics ke waqt background halka dark (graphics pop karte hain)
    "jumpcut_reframe": True,           # har cut pe framing badlo (1.0x / 1.08x) — pro talking-head trick
    "use_vision_thumbnail": True,
    "brand_handle": "@yourhandle",
    "width": 1080, "height": 1920, "fps": 30,
    "x264_preset": "veryfast", "crf": 21,
    "video_encoder": "auto",           # auto (Intel QSV try, warna CPU) / h264_qsv / libx264
    "hw_decode": True,                 # Intel GPU se video decode (4K/HEVC phone videos ke liye bara farq)
    # --- Publishing ---
    "youtube_client_secret": str(DATA / "client_secret.json"),
    "youtube_privacy": "public",
    "youtube_category": "27",          # Education
    "youtube_native_schedule": True,
    "ig_user_id": "",
    "ig_access_token": "",
    "graph_version": "v26.0",
}
SECRET_KEYS = {"gemini_api_key", "groq_api_key", "ig_access_token"}
_lock = threading.Lock()


def settings() -> dict:
    with _lock:
        data = {}
        if SETTINGS_FILE.exists():
            try:
                data = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
            except Exception:
                data = {}
        # purani settings (Grok) -> Groq migration
        if data.get("grok_api_key", "").startswith("gsk_") and not data.get("groq_api_key"):
            data["groq_api_key"] = data["grok_api_key"]
        for k in ("grok_api_key", "grok_model", "grok_base_url"):
            data.pop(k, None)
        if isinstance(data.get("llm_order"), list):
            data["llm_order"] = ["groq" if x == "grok" else x for x in data["llm_order"]]
        if int(data.get("settings_version", 1)) < 3:      # purani defaults ko naye defaults pe lao
            if data.get("whisper_model") == "base":
                data["whisper_model"] = "small"
            if data.get("grade_look") in ("clean", "teal_orange"):
                data["grade_look"] = "cinematic"
            data["settings_version"] = 3
        if data.get("gemini_model") == "gemini-flash-latest":
            data.pop("gemini_model")          # 404 wala alias -> auto-detect
        if data.get("gemini_lite_model") == "gemini-flash-lite-latest":
            data.pop("gemini_lite_model")
        return {**DEFAULTS, **data}


def save_settings(new: dict) -> dict:
    cur = settings()
    for k, v in new.items():
        if k not in DEFAULTS:
            continue
        if k in SECRET_KEYS and isinstance(v, str) and v.startswith("••"):
            continue  # masked value wapas aya, purana rakho
        default = DEFAULTS[k]
        try:  # UI se sab string aata hai, type theek karo
            if isinstance(default, bool):
                v = v if isinstance(v, bool) else str(v).lower() in ("1", "true", "yes", "on")
            elif isinstance(default, int):
                v = int(v)
            elif isinstance(default, float):
                v = float(v)
            elif isinstance(default, list) and isinstance(v, str):
                v = [x.strip() for x in v.split(",") if x.strip()]
        except (TypeError, ValueError):
            continue
        cur[k] = v
    with _lock:
        SETTINGS_FILE.write_text(json.dumps(cur, indent=2, ensure_ascii=False), encoding="utf-8")
    return cur


def public_settings() -> dict:
    s = settings()
    for k in SECRET_KEYS:
        if s.get(k):
            s[k] = "••••" + s[k][-4:]
    return s


def day_dir(day_id: int) -> Path:
    p = DAYS_DIR / str(day_id)
    p.mkdir(parents=True, exist_ok=True)
    return p
