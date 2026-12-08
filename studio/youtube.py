"""YouTube upload through the official YouTube Data API v3.

Setup (once):
1. Google Cloud console: create a project, enable "YouTube Data API v3".
2. OAuth consent screen (External, add yourself as test user), then create an
   OAuth client ID of type "Desktop app". Download it as secrets/client_secret.json.
3. Run `python -m studio auth youtube` on your own computer (opens a browser).
   This writes secrets/youtube_token.json, which contains a refresh token.

Notes:
- videos.insert costs 1,600 quota units by Google's quota calculator (default
  10,000/day), so about 6 uploads per project per day. Check your console.
- Until your API project passes Google's compliance audit, every upload from it
  is locked to private. That is fine here: private uploads are the review queue.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from .config import SECRETS_DIR

# upload + read the channel; force-ssl for caption tracks; yt-analytics for the channel's own statistics. A token
# made before force-ssl/yt-analytics were added keeps working for uploads (it is used with its own scopes); run
# `python -m studio auth youtube` again to grant the new ones.
SCOPES = ["https://www.googleapis.com/auth/youtube.upload",
          "https://www.googleapis.com/auth/youtube.readonly",
          "https://www.googleapis.com/auth/youtube.force-ssl",
          "https://www.googleapis.com/auth/yt-analytics.readonly"]
CAPTION_SCOPE = SCOPES[2]
ANALYTICS_SCOPE = SCOPES[3]
TOKEN = SECRETS_DIR / "youtube_token.json"
CLIENT = SECRETS_DIR / "client_secret.json"


def authorize() -> None:
    from google_auth_oauthlib.flow import InstalledAppFlow

    if not CLIENT.exists():
        raise SystemExit(f"Missing {CLIENT}. Download the Desktop OAuth client JSON from Google Cloud.")
    flow = InstalledAppFlow.from_client_secrets_file(str(CLIENT), SCOPES)
    creds = flow.run_local_server(port=0, prompt="consent", access_type="offline")
    TOKEN.parent.mkdir(parents=True, exist_ok=True)
    TOKEN.write_text(creds.to_json())
    print(f"Saved {TOKEN}. For GitHub Actions, store its contents as the YOUTUBE_TOKEN_JSON secret.")
    for cid, title in my_channels().items():
        print(f"This token uploads to: {title} (channel id {cid}). Put that id in config/channels/human-experiment.json (youtube.channel_id).")


def my_channels() -> dict:
    """{channel id: title} for the channel the token belongs to."""
    items = _service().channels().list(part="snippet", mine=True).execute().get("items", [])
    return {c["id"]: c["snippet"]["title"] for c in items}


def check_channel(expected_id: str) -> None:
    """Refuse to upload with a token for another channel (the same Google account may own the Shorts channel)."""
    if not expected_id:
        raise SystemExit("Set youtube.channel_id in config/channels/human-experiment.json before uploading "
                         "(`python -m studio auth youtube` prints it).")
    mine = my_channels()
    if expected_id not in mine:
        raise SystemExit(f"The YouTube token belongs to {mine or 'no channel'}, not channel {expected_id}. "
                         "Run `python -m studio auth youtube` again and pick The Human Experiment.")


def _credentials():
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials

    raw = os.environ.get("YOUTUBE_TOKEN_JSON")
    if raw:
        creds = Credentials.from_authorized_user_info(json.loads(raw))
    elif TOKEN.exists():
        creds = Credentials.from_authorized_user_file(str(TOKEN))
    else:
        raise SystemExit("No YouTube credentials. Run `python -m studio auth youtube` first.")
    if not creds.valid:
        creds.refresh(Request())
    return creds


def _service():
    from googleapiclient.discovery import build

    return build("youtube", "v3", credentials=_credentials(), cache_discovery=False)


def upload(video: Path, metadata: dict, yt_cfg: dict, privacy: str = "private",
           publish_at: str | None = None) -> str:
    from googleapiclient.http import MediaFileUpload

    status = {
        "privacyStatus": "private" if publish_at else privacy,
        "selfDeclaredMadeForKids": yt_cfg.get("made_for_kids", False),
        # Disclose synthetic media (AI voice). YouTube says the label alone does not
        # affect reach or monetization.
        "containsSyntheticMedia": yt_cfg.get("contains_synthetic_media", True),
    }
    if publish_at:
        status["publishAt"] = publish_at  # RFC3339, video must be private until then
    body = {
        "snippet": {
            "title": metadata["title"],
            "description": metadata["description"],
            "tags": metadata.get("tags", []),
            "categoryId": yt_cfg.get("category_id", "25"),
            "defaultLanguage": yt_cfg.get("default_language", "en"),
            "defaultAudioLanguage": yt_cfg.get("default_language", "en"),
        },
        "status": status,
    }
    request = _service().videos().insert(
        part="snippet,status", body=body,
        media_body=MediaFileUpload(str(video), mimetype="video/mp4", chunksize=8 * 1024 * 1024, resumable=True),
    )
    response = None
    while response is None:
        progress, response = request.next_chunk()
        if progress:
            print(f"  uploaded {int(progress.progress() * 100)}%")
    return response["id"]


def set_visibility(video_id: str, privacy: str = "public", publish_at: str | None = None, synthetic: bool = True) -> None:
    yt = _service()
    current = yt.videos().list(part="status", id=video_id).execute()["items"][0]["status"]
    current["privacyStatus"] = "private" if publish_at else privacy
    if publish_at:
        current["publishAt"] = publish_at
    # videos.list never returns containsSyntheticMedia: writing the status back without it would silently drop the
    # AI disclosure. Every status write sets it explicitly (studio fix, Dec 2026).
    current["containsSyntheticMedia"] = synthetic
    yt.videos().update(part="status", body={"id": video_id, "status": current}).execute()


def set_description(video_id: str, description: str) -> None:
    """Replace only the description (the snippet write needs title and category, which are read back first)."""
    yt = _service()
    snip = yt.videos().list(part="snippet", id=video_id).execute()["items"][0]["snippet"]
    body = {"title": snip["title"], "categoryId": snip["categoryId"], "description": description,
            "tags": snip.get("tags", []), "defaultLanguage": snip.get("defaultLanguage", "en")}
    yt.videos().update(part="snippet", body={"id": video_id, "snippet": body}).execute()


def set_thumbnail(video_id: str, image: Path) -> bool:
    """Custom thumbnails need a verified YouTube account (phone check); without it the upload keeps YouTube's frame."""
    from googleapiclient.errors import HttpError
    from googleapiclient.http import MediaFileUpload

    try:
        _service().thumbnails().set(videoId=video_id, media_body=MediaFileUpload(str(image), mimetype="image/png")).execute()
        return True
    except HttpError as e:
        print(f"  ! thumbnail not set ({e.status_code}); verify the channel by phone to allow custom thumbnails")
        return False


def has_scope(scope: str) -> bool:
    return scope in (_credentials().scopes or [])


def upload_captions(video_id: str, srt: Path, language: str = "en", name: str = "English") -> bool:
    """Upload a caption track (SRT). Needs the youtube.force-ssl scope; without it this only prints what to do."""
    from googleapiclient.errors import HttpError
    from googleapiclient.http import MediaFileUpload

    if not has_scope(CAPTION_SCOPE):
        print("  ! captions not uploaded: the YouTube token lacks the captions permission. Run "
              "`python -m studio auth youtube` again and update the YOUTUBE_TOKEN_JSON secret.")
        return False
    body = {"snippet": {"videoId": video_id, "language": language, "name": name, "isDraft": False}}
    try:
        _service().captions().insert(part="snippet", body=body,
                                     media_body=MediaFileUpload(str(srt), mimetype="application/octet-stream")).execute()
    except HttpError as e:
        print(f"  ! captions not uploaded ({e.status_code})")
        return False
    print(f"  captions uploaded ({language})")
    return True


def my_uploads(limit: int = 500) -> list[dict]:
    """The channel's uploads, private and scheduled ones included (the token is the owner's): id, title, tags,
    description, privacy, publishAt and duration."""
    svc = _service()
    playlist = svc.channels().list(part="contentDetails", mine=True).execute()["items"][0][
        "contentDetails"]["relatedPlaylists"]["uploads"]
    ids, token = [], None
    while len(ids) < limit:
        res = svc.playlistItems().list(part="contentDetails", playlistId=playlist, maxResults=50,
                                       pageToken=token).execute()
        ids += [i["contentDetails"]["videoId"] for i in res.get("items", [])]
        token = res.get("nextPageToken")
        if not token:
            break
    out = []
    for i in range(0, len(ids), 50):
        res = svc.videos().list(part="snippet,status,contentDetails", id=",".join(ids[i:i + 50])).execute()
        for v in res.get("items", []):
            out.append({"id": v["id"], "title": v["snippet"]["title"], "tags": v["snippet"].get("tags", []),
                        "description": v["snippet"].get("description", ""),
                        "published": v["snippet"]["publishedAt"], "privacy": v["status"]["privacyStatus"],
                        "publish_at": v["status"].get("publishAt"), "duration": v["contentDetails"]["duration"]})
    return out
