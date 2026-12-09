"""Instagram Publisher: Graph API (Facebook Login for Business) resumable upload.
Local file direct upload hoti hai: public URL/hosting ki zaroorat nahi.
Flow: create container (REELS, upload_type=resumable) -> rupload.facebook.com pe bytes -> status poll -> publish."""
import os, time
from pathlib import Path
import httpx
from ..config import settings


def _cfg():
    s = settings()
    if not s["ig_user_id"] or not s["ig_access_token"]:
        raise RuntimeError("Instagram user id / access token Settings me missing hai")
    return s["ig_user_id"], s["ig_access_token"], s["graph_version"]


def check():
    uid, tok, ver = _cfg()
    r = httpx.get(f"https://graph.facebook.com/{ver}/{uid}", params={"fields": "username", "access_token": tok},
                  timeout=30)
    r.raise_for_status()
    return r.json().get("username")


def publish_reel(video: Path, caption: str, thumb_offset_ms: int | None = None, log=print):
    uid, tok, ver = _cfg()
    base = f"https://graph.facebook.com/{ver}"
    params = {"media_type": "REELS", "upload_type": "resumable", "caption": caption[:2200],
              "share_to_feed": "true", "access_token": tok}
    if thumb_offset_ms is not None:
        params["thumb_offset"] = int(thumb_offset_ms)
    with httpx.Client(timeout=120) as c:
        r = c.post(f"{base}/{uid}/media", params=params)
        if r.status_code >= 400:
            raise RuntimeError(f"IG container error: {r.text[:400]}")
        cid = r.json()["id"]
        log(f"IG container {cid} bana, upload shuru")
        size = os.path.getsize(video)
        with open(video, "rb") as f:
            up = c.post(f"https://rupload.facebook.com/ig-api-upload/{ver}/{cid}",
                        headers={"Authorization": f"OAuth {tok}", "offset": "0", "file_size": str(size)},
                        content=f.read(), timeout=900)
        if up.status_code >= 400:
            raise RuntimeError(f"IG upload error: {up.text[:400]}")
        for _ in range(60):  # ~10 min tak processing ka wait
            st = c.get(f"{base}/{cid}", params={"fields": "status_code,status", "access_token": tok}).json()
            code = st.get("status_code")
            if code == "FINISHED":
                break
            if code in ("ERROR", "EXPIRED"):
                raise RuntimeError(f"IG processing fail: {st}")
            time.sleep(10)
        else:
            raise RuntimeError("IG processing timeout")
        pub = c.post(f"{base}/{uid}/media_publish", params={"creation_id": cid, "access_token": tok})
        if pub.status_code >= 400:
            raise RuntimeError(f"IG publish error: {pub.text[:400]}")
        return pub.json()["id"]
