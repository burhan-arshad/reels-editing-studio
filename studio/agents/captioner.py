"""Caption Agent: video me boli gayi awaaz ke words ko Roman Urdu me likhta hai — 1:1.
ASR ka har word ek Roman word banta hai (same count, same timing). AI ko jumle badalne, script copy karne
ya words add/remove karne ka mauqa hi nahi: output length mismatch ho to batch chhota karke dobara."""
import re
from ..llm import ask, note

ENGLISH_FUNCTION = set("""is the a an of to and what this that it in we you are can will be for on with as at by from or if so but
not do does did have has how why when where which who they he she i my your our their me us them there here then than also very just
about into over after before more most some any all one two three""".split())

# Urdu function words: AI translate kare to yahan se pakka Roman Urdu
URDU_DICT = {"کیا": "kya", "ہے": "hai", "ہیں": "hain", "ہو": "ho", "تھا": "tha", "تھی": "thi", "تھے": "the", "کی": "ki", "کا": "ka",
             "کے": "ke", "کو": "ko", "میں": "mein", "سے": "se", "پر": "par", "اور": "aur", "یہ": "yeh", "وہ": "woh", "ہم": "hum",
             "آپ": "aap", "تم": "tum", "میں،": "main", "نہیں": "nahi", "تو": "to", "بھی": "bhi", "ہی": "hi", "جو": "jo",
             "کہ": "ke", "لیے": "liye", "لئے": "liye", "ساتھ": "saath", "ایک": "ek", "دو": "do", "تین": "teen", "اس": "is",
             "ان": "in", "اب": "ab", "جب": "jab", "تب": "tab", "پھر": "phir", "کیوں": "kyun", "کیسے": "kaise", "کب": "kab",
             "کہاں": "kahan", "کون": "kaun", "کچھ": "kuch", "سب": "sab", "بہت": "bohat", "ہوتا": "hota", "ہوتی": "hoti",
             "ہوتے": "hote", "کرتا": "karta", "کرتی": "karti", "کرتے": "karte", "کر": "kar", "کرنا": "karna", "کرو": "karo",
             "دیکھو": "dekho", "دیکھیں": "dekhein", "سمجھو": "samjho", "مثال": "misaal", "یعنی": "yani", "مطلب": "matlab",
             "لیکن": "lekin", "اگر": "agar", "تو،": "to", "ہوگا": "hoga", "ہوگی": "hogi", "سکتا": "sakta", "سکتی": "sakti",
             "سکتے": "sakte", "چاہیے": "chahiye", "والا": "wala", "والی": "wali", "والے": "wale", "جیسے": "jaise",
             "طرح": "tarah", "ڈیٹا": "data", "مشین": "machine", "لرننگ": "learning", "ماڈل": "model", "کمپیوٹر": "computer"}

SYS = """You transliterate speech-recognition tokens into Roman Urdu, ONE output token per input token.
Rules: (1) Output exactly as many tokens as input, same order. (2) Never paraphrase, translate, add, merge, split or drop.
(3) Urdu/Hindi-script tokens -> ROMAN URDU (Urdu words written in English letters), NEVER an English translation.
Examples: کیا ہے -> kya hai | ہم سیکھتے ہیں -> hum seekhte hain | یہ کمپیوٹر ہے -> yeh computer hai | میں نہیں جانتا -> main nahi jaanta
(common WhatsApp spellings: kya, hai, aap, hum, nahi, mein, ka, ki, ko, yeh, woh, kyun, seekhna, matlab). (4) English words (even if written in Urdu script, e.g. مشین لرننگ) -> normal English spelling
(machine learning, dataset, model, training). (5) Tokens already in Latin letters or digits stay unchanged. (6) No punctuation changes."""

PROMPT = """Topic context (spelling of technical terms): {ctx}

Tokens (index: token):
{rows}

Return ONLY JSON: {{"r": ["roman token for index 0", "..."]}} with EXACTLY {n} items."""

LATIN = re.compile(r"^[\x00-\x7F]+$")


def _guard(out, tokens):
    """AI ne Urdu word ka English translation de diya (is/the/what...) to dictionary se Roman Urdu karo."""
    fixed = []
    for o, t in zip(out, tokens):
        if not LATIN.match(t):
            clean = t.strip("۔،,.?!؟")
            if t in URDU_DICT or clean in URDU_DICT:
                words = o.lower().split()
                if any(w in ENGLISH_FUNCTION for w in words) or len(words) > 1 or not LATIN.match(o):
                    o = URDU_DICT.get(t) or URDU_DICT.get(clean)
            elif not LATIN.match(o):                 # abhi tak Urdu script: dictionary me nahi to rehne do (review me theek hoga)
                pass
        fixed.append(o)
    return fixed


def _translated_fraction(out, tokens):
    urdu = [(o, t) for o, t in zip(out, tokens) if not LATIN.match(t)]
    if not urdu:
        return 0.0
    bad = sum(1 for o, _t in urdu if o.lower() in ENGLISH_FUNCTION or len(o.split()) > 1)
    return bad / len(urdu)


def _batch(tokens, ctx, depth=0, strict=False):
    """tokens: list[str] -> list[str] (same length)."""
    need = [i for i, t in enumerate(tokens) if not LATIN.match(t)]
    if not need:
        return list(tokens)
    rows = "\n".join(f"{i}: {t}" for i, t in enumerate(tokens))
    try:
        warn = ("WARNING: your previous answer was an ENGLISH TRANSLATION. Do NOT translate. Output Roman Urdu "
                "transliteration only (kya hai, hum, aap, nahi, mein...).\n") if strict else ""
        data = ask(warn + PROMPT.format(ctx=ctx or "AI, machine learning", rows=rows, n=len(tokens)),
                   system=SYS, json_mode=True, temperature=0.0 if strict else 0.1)
        out = [str(x).strip() for x in data.get("r", [])]
        if not strict and len(out) == len(tokens) and _translated_fraction(out, tokens) > 0.15:
            note("Caption: AI ne English translation di, strict mode me dobara")
            return _batch(tokens, ctx, depth, strict=True)
    except Exception:
        if depth == 0:
            raise
        out = []
    if len(out) == len(tokens):
        return _guard([o if o else t for o, t in zip(out, tokens)], tokens)
    if len(tokens) <= 8 or depth >= 4:           # chhote batch me bhi mismatch: jo mile le lo, baaki raw
        note(f"Caption: {len(tokens)} tokens me count mismatch, raw rakha")
        return _guard([out[i] if i < len(out) and out[i] else t for i, t in enumerate(tokens)], tokens)
    mid = len(tokens) // 2
    return _batch(tokens[:mid], ctx, depth + 1) + _batch(tokens[mid:], ctx, depth + 1)


def romanize_words(words, ctx="", size=60):
    """words: [{w,start,end}] -> same list with w in Roman Urdu."""
    toks = [w["w"] for w in words]
    out = []
    for i in range(0, len(toks), size):
        out += _batch(toks[i:i + size], ctx)
    return [{"w": r, "start": w["start"], "end": w["end"]} for r, w in zip(out, words)]
