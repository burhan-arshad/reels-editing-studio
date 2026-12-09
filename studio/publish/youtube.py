"""YouTube Publisher: OAuth (installed app) + resumable upload + native scheduling (publishAt)."""
import time
from pathlib import Path
from ..config import settings, DATA

SCOPES = ["https://www.googleapis.com/auth/youtube.upload", "https://www.googleapis.com/auth/youtube"]
TOKEN = DATA / "yt_token.json"


def _creds(interactive=False):
    from google.oauth2.credentials import Credentials
    from google.auth.transport.requests import Request
    from google_auth_oauthlib.flow import InstalledAppFlow
    creds = Credentials.from_authorized_user_file(str(TOKEN), SCOPES) if TOKEN.exists() else None
    if creds and creds.expired and creds.refresh_token:
        creds.refresh(Request())
        TOKEN.write_text(creds.to_json())
    if not creds or not creds.valid:
        if not interactive:
            raise RuntimeError("YouTube connect nahi hai: Settings > 'Connect YouTube' dabao")
        secret = Path(settings()["youtube_client_secret"])
        if not secret.exists():
            raise RuntimeError(f"client_secret.json nahi mila: {secret}")
        flow = InstalledAppFlow.from_client_secrets_file(str(secret), SCOPES)
        creds = flow.run_local_server(port=0, open_browser=True)
        TOKEN.write_text(creds.to_json())
    return creds


def connect():
    _creds(interactive=True)
    return True


def is_connected():
    try:
        _creds(False)
        return True
    except Exception:
        return False


def upload(video: Path, title, description, tags, publish_at_iso=None, thumbnail: Path | None = None, log=print):
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload
    from googleapiclient.errors import HttpError
    s = settings()
    yt = build("youtube", "v3", credentials=_creds(False), cache_discovery=False)
    status = {"privacyStatus": s["youtube_privacy"], "selfDeclaredMadeForKids": False}
    if publish_at_iso:
        status = {"privacyStatus": "private", "publishAt": publish_at_iso, "selfDeclaredMadeForKids": False}
    body = {"snippet": {"title": title[:100], "description": description[:4900],
                        "tags": tags[:30], "categoryId": str(s["youtube_category"]),
                        "defaultLanguage": "ur", "defaultAudioLanguage": "ur"},
            "status": status}
    media = MediaFileUpload(str(video), chunksize=8 * 1024 * 1024, resumable=True, mimetype="video/mp4")
    req = yt.videos().insert(part="snippet,status", body=body, media_body=media)
    resp, tries = None, 0
    while resp is None:
        try:
            st, resp = req.next_chunk()
            if st:
                log(f"YouTube upload {int(st.progress() * 100)}%")
        except HttpError as e:
            if e.resp.status in (500, 502, 503, 504) and tries < 5:
                tries += 1
                time.sleep(2 ** tries)
                continue
            raise
    vid = resp["id"]
    if thumbnail and Path(thumbnail).exists():
        try:
            yt.thumbnails().set(videoId=vid, media_body=MediaFileUpload(str(thumbnail))).execute()
        except Exception as e:  # unverified channel pe thumbnail allowed nahi hota
            log(f"Thumbnail skip: {str(e)[:150]}")
    return vid
