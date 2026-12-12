"""LLM router with automatic model switching.
- Har provider ke saare available models ka pool (Gemini: flash -> flash-lite -> baaki; Groq: llama/gpt-oss/qwen...).
- Model busy (429 / 503 / overloaded / timeout) -> us model ko cooldown, foran agla model.
- Model 404 / band -> 24 ghante ke liye skip, agla model.
- JSON kharab aya -> agla model.
- Sab cooldown pe hon to sab se jaldi free hone wale ka intezar (max ~6 min total)."""
import json, re, time, threading, collections
import httpx
from .config import settings

TIMEOUT_S = 150
TOTAL_BUDGET_S = 420
ACTIVITY = collections.deque(maxlen=80)
_cool, _pools, _lock = {}, {}, threading.Lock()


class LLMError(Exception):
    """Config masla (key galat / koi model nahi)."""


class Busy(Exception):
    def __init__(self, msg, cool=60):
        super().__init__(msg)
        self.cool = cool


class Dead(Exception):
    pass


def _file_logger():
    import logging, logging.handlers
    from .config import DATA
    lg = logging.getLogger("studio")
    if not lg.handlers:
        h = logging.handlers.RotatingFileHandler(DATA / "studio.log", maxBytes=1_000_000, backupCount=3, encoding="utf-8")
        h.setFormatter(logging.Formatter("%(asctime)s %(message)s"))
        lg.addHandler(h)
        lg.setLevel(logging.INFO)
    return lg


def note(msg):
    """Live activity: UI panel + run.bat window + data/studio.log (rotating)."""
    line = f"[{time.strftime('%H:%M:%S')}] {msg}"
    ACTIVITY.append(line)
    print(line, flush=True)
    try:
        _file_logger().info(msg)
    except Exception:
        pass


def parse_json(text: str):
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip(), flags=re.S).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        m = re.search(r"(\{.*\}|\[.*\])", text, flags=re.S)
        if m:
            return json.loads(m.group(1))
        raise


def _classify(e: Exception):
    """Error ko Busy / Dead / LLMError / normal me badlo."""
    msg = str(e) or type(e).__name__
    low = msg.lower()
    if any(k in msg for k in ("API_KEY_INVALID", "API key not valid", "PERMISSION_DENIED", "invalid_api_key")) \
            or "401" in msg[:40]:
        return LLMError(f"key galat hai: {msg[:150]}")
    if "404" in msg or "NOT_FOUND" in msg or "not supported" in low or "decommissioned" in low \
            or "model_not_found" in low or "does not exist" in low:
        return Dead(msg[:200])
    if any(k in msg for k in ("429", "RESOURCE_EXHAUSTED")) or "rate limit" in low or "quota" in low:
        m = re.search(r"retry(?:Delay|[ _-]after)?\D{0,10}(\d+(?:\.\d+)?)s", msg, re.I)
        return Busy("rate limit / quota", min(300, float(m.group(1)) + 2) if m else 75)
    if any(k in msg for k in ("503", "UNAVAILABLE", "500", "502", "504", "INTERNAL")) or "overloaded" in low:
        return Busy("server busy", 45)
    if "timed out" in low or "timeout" in low:
        return Busy(f"{TIMEOUT_S}s me jawab nahi aya", 60)
    return e


# ---------------- Gemini ----------------
SKIP = ("image", "tts", "live", "embedding", "audio", "native", "learnlm", "gemma", "computer", "robotics", "aqa")


def _ver(n):
    m = re.search(r"gemini-(\d+(?:\.\d+)?)", n)
    return float(m.group(1)) if m else 0.0


_clients = {}


def _gclient(timeout=TIMEOUT_S):
    """Client cache: temporary client garbage-collect hokar band ho jata tha ('client has been closed')."""
    from google import genai
    from google.genai import types
    key = (settings()["gemini_api_key"], int(timeout))
    with _lock:
        c = _clients.get(key)
        if c is None:
            c = genai.Client(api_key=key[0], http_options=types.HttpOptions(timeout=int(timeout * 1000)))
            _clients[key] = c
        return c


def _reset_clients():
    with _lock:
        _clients.clear()


def gemini_models():
    out = []
    client = _gclient(30)
    for m in list(client.models.list()):
        name = m.name.split("/")[-1]
        acts = getattr(m, "supported_actions", None) or []
        if acts and "generateContent" not in acts:
            continue
        if "gemini" in name and not any(x in name for x in SKIP):
            out.append(name)
    return out


def rank_gemini(names, lite):
    def key(n):
        tier = 0 if "flash" in n and ("lite" in n) == lite else 1 if "flash" in n else 2
        return (tier, ("preview" in n or "exp" in n), -_ver(n), "latest" in n, len(n))
    return sorted(set(names), key=key)


def _gemini_call(model, prompt, system, json_mode, images, temperature=0.7):
    from google.genai import types
    client = _gclient()
    contents = [types.Part.from_bytes(data=b, mime_type="image/jpeg") for b in (images or [])] + [prompt]
    kw = dict(system_instruction=system or None, temperature=temperature,
              response_mime_type="application/json" if json_mode else "text/plain")
    if settings().get("gemini_fast", True):
        kw["thinking_config"] = types.ThinkingConfig(thinking_budget=0)
    try:
        r = client.models.generate_content(model=model, contents=contents, config=types.GenerateContentConfig(**kw))
    except Exception as e:
        if "thinking" in str(e).lower() and "thinking_config" in kw:   # model thinking band nahi karta
            kw.pop("thinking_config")
            r = client.models.generate_content(model=model, contents=contents,
                                               config=types.GenerateContentConfig(**kw))
        else:
            raise
    if not r.text:
        raise Busy("khali jawab", 20)
    return r.text


# ---------------- Groq ----------------
GROQ_PREF = ("llama-3.3-70b", "gpt-oss-120b", "qwen3", "kimi", "llama-4-maverick", "llama-4-scout",
             "gpt-oss-20b", "llama-3.1-8b")


def groq_models():
    s = settings()
    r = httpx.get(f"{s['groq_base_url'].rstrip('/')}/models",
                  headers={"Authorization": f"Bearer {s['groq_api_key']}"}, timeout=30)
    if r.status_code in (401, 403):
        raise LLMError("Groq key galat hai (console.groq.com se gsk_... key lo)")
    r.raise_for_status()
    ids = [m["id"] for m in r.json().get("data", []) if m.get("active", True)]
    ids = [i for i in ids if not any(x in i for x in ("whisper", "guard", "tts", "playai", "orpheus", "distil", "compound"))]
    return sorted(ids, key=lambda i: next((k for k, p in enumerate(GROQ_PREF) if p in i), 99))


def _groq_call(model, prompt, system, json_mode, images, temperature=0.7):
    if images:
        raise Dead("Groq pe images nahi")
    s = settings()
    body = {"model": model, "temperature": temperature,
            "messages": ([{"role": "system", "content": system}] if system else [])
            + [{"role": "user", "content": prompt + ("\nReturn valid JSON only." if json_mode else "")}]}
    if json_mode:
        body["response_format"] = {"type": "json_object"}
    r = httpx.post(f"{s['groq_base_url'].rstrip('/')}/chat/completions", json=body,
                   headers={"Authorization": f"Bearer {s['groq_api_key']}"}, timeout=TIMEOUT_S)
    if r.status_code >= 400:
        raise RuntimeError(f"{r.status_code} {r.text[:300]}")
    return r.json()["choices"][0]["message"]["content"]


PROVIDERS = {
    "gemini": {"key": "gemini_api_key", "list": gemini_models, "call": _gemini_call},
    "groq": {"key": "groq_api_key", "list": groq_models, "call": _groq_call},
}


def pool(provider, lite=False):
    """Provider ke models, behtareen pehle. 1 ghanta cache."""
    s = settings()
    ck = (provider, lite)
    with _lock:
        hit = _pools.get(ck)
        if hit and time.time() - hit[0] < 3600:
            return hit[1]
    names = PROVIDERS[provider]["list"]()
    if provider == "gemini":
        names = rank_gemini(names, lite)
        pinned = s["gemini_lite_model" if lite else "gemini_model"]
    else:
        pinned = s["groq_model"]
    if pinned and pinned != "auto":
        names = [pinned] + [n for n in names if n != pinned]
    names = names[:6]
    with _lock:
        _pools[ck] = (time.time(), names)
    return names


def ask(prompt, system="", json_mode=False, lite=False, images=None, budget=None, temperature=0.7):
    """budget = max seconds (chhote/optional kaam ke liye kam rakho taake pipeline na ruke)."""
    s = settings()
    budget = budget or TOTAL_BUDGET_S
    t_start, errors = time.time(), []
    while time.time() - t_start < budget:
        tried_any, soonest = False, None
        for prov in s["llm_order"]:
            if prov not in PROVIDERS or not s.get(PROVIDERS[prov]["key"]):
                continue
            try:
                models = pool(prov, lite)
            except Exception as e:
                if "closed" in str(e).lower():
                    _reset_clients()
                errors.append(f"{prov}: {str(e)[:150]}")
                note(f"{prov}: models list nahi mili ({str(e)[:100]})")
                continue
            for model in models:
                ck = f"{prov}:{model}"
                until = _cool.get(ck, 0)
                if until > time.time():
                    soonest = until if soonest is None else min(soonest, until)
                    continue
                tried_any = True
                try:
                    note(f"{prov} · {model} se jawab ka intezar...")
                    t0 = time.time()
                    text = PROVIDERS[prov]["call"](model, prompt, system, json_mode, images, temperature)
                    out = parse_json(text) if json_mode else text
                    note(f"{model} ne {time.time() - t0:.0f}s me jawab diya")
                    return out
                except json.JSONDecodeError:
                    errors.append(f"{model}: JSON kharab")
                    note(f"{model} ka JSON kharab tha → agla model")
                    _cool[ck] = time.time() + 30
                except Exception as e:
                    if "client has been closed" in str(e).lower():
                        _reset_clients()
                        note(f"{model}: connection reset, dobara try")
                        continue
                    c = _classify(e)
                    if isinstance(c, LLMError):
                        errors.append(f"{prov}: {c}")
                        note(f"{prov}: {c}")
                        break                       # is provider ke baaki models bhi isi key pe hain
                    if isinstance(c, Dead):
                        _cool[ck] = time.time() + 86400
                        note(f"{model} available nahi → agla model")
                    elif isinstance(c, Busy):
                        _cool[ck] = time.time() + c.cool
                        note(f"{model} busy ({c}) → agla model")
                    else:
                        _cool[ck] = time.time() + 20
                        note(f"{model} error: {str(c)[:120]} → agla model")
                    errors.append(f"{model}: {str(c)[:150]}")
        if not tried_any and soonest is None:
            break                                   # koi provider/key hi nahi
        if soonest:
            wait = max(2, min(60, soonest - time.time(), budget - (time.time() - t_start)))
            if wait <= 2 and time.time() - t_start >= budget - 2:
                break
            note(f"Sab models busy, {wait:.0f}s intezar...")
            time.sleep(wait)
    raise LLMError("AI models se jawab nahi mila:\n" + "\n".join(errors[-6:]) +
                   ("" if errors else "\nSettings me Gemini ya Groq key dalo"))


def diagnose():
    out = {}
    s = settings()
    for prov in ("gemini", "groq"):
        if not s.get(PROVIDERS[prov]["key"]):
            continue
        try:
            with _lock:
                _pools.pop((prov, False), None)
                _pools.pop((prov, True), None)
            out[prov] = {"ok": True, "models": pool(prov, False),
                         "cooling": [k.split(":", 1)[1] for k, v in _cool.items()
                                     if k.startswith(prov) and v > time.time()]}
        except Exception as e:
            out[prov] = {"ok": False, "error": str(e)[:300]}
    return out
