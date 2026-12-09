"""SQLite storage: series + days. JSON columns me agents ka output."""
import json, sqlite3, threading
from datetime import datetime
from .config import DATA

DB_PATH = DATA / "studio.db"
_lock = threading.RLock()

SCHEMA = """
CREATE TABLE IF NOT EXISTS series(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  topic TEXT, level TEXT, title TEXT, plan TEXT, created TEXT);
CREATE TABLE IF NOT EXISTS days(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  series_id INTEGER, day_no INTEGER, title TEXT, mode TEXT,
  plan TEXT, script TEXT, status TEXT DEFAULT 'planned',
  raw_main TEXT, raw_screen TEXT, edit_state TEXT, meta TEXT,
  publish TEXT, scheduled_at TEXT, error TEXT, updated TEXT);
"""
JSON_COLS = {"plan", "script", "edit_state", "meta", "publish"}


def conn():
    c = sqlite3.connect(DB_PATH, check_same_thread=False, timeout=30)
    c.row_factory = sqlite3.Row
    return c


def init():
    with _lock, conn() as c:
        c.executescript(SCHEMA)


def _row(r):
    if r is None:
        return None
    d = dict(r)
    for k in JSON_COLS & d.keys():
        d[k] = json.loads(d[k]) if d[k] else None
    return d


def _enc(vals):
    return {k: (json.dumps(v, ensure_ascii=False) if k in JSON_COLS and v is not None else v) for k, v in vals.items()}


def q(sql, args=()):
    with _lock, conn() as c:
        return [_row(r) for r in c.execute(sql, args).fetchall()]


def q1(sql, args=()):
    r = q(sql, args)
    return r[0] if r else None


def execute(sql, args=()):
    with _lock, conn() as c:
        c.execute(sql, args)


def insert(table, **vals):
    vals = _enc(vals)
    cols = ",".join(vals)
    with _lock, conn() as c:
        cur = c.execute(f"INSERT INTO {table}({cols}) VALUES({','.join('?' * len(vals))})", tuple(vals.values()))
        return cur.lastrowid


def update(table, row_id, **vals):
    if table == "days":
        vals["updated"] = datetime.now().isoformat(timespec="seconds")
    vals = _enc(vals)
    sets = ",".join(f"{k}=?" for k in vals)
    with _lock, conn() as c:
        c.execute(f"UPDATE {table} SET {sets} WHERE id=?", (*vals.values(), row_id))


def get_day(day_id):
    return q1("SELECT * FROM days WHERE id=?", (day_id,))


def get_series(sid):
    s = q1("SELECT * FROM series WHERE id=?", (sid,))
    if s:
        s["days"] = q("SELECT id,day_no,title,mode,status,scheduled_at FROM days "
                      "WHERE series_id=? ORDER BY day_no", (sid,))
    return s
