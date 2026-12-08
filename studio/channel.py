"""The YouTube side: channel setup, private uploads and publishing after the human review.

  upload   a rendered job (out/<slug>-<script>/) goes up as PRIVATE, with captions, thumbnail (if
           out/<job>/thumbnail.png exists) and the episode's playlists. It refuses while `check` has anything
           blocking. The job's REVIEW.md is copied to published/<job>.md with the video id: that committed file is
           the checklist the owner ticks (published/ is git-ignored while this repo is public).
  publish  makes an uploaded video public (or schedules it), and refuses until every box in published/<job>.md
           is ticked. Only the owner runs this.
  setup    the channel itself: description (branding/about.txt), keywords, banner and playlists. The avatar can
           only be set in YouTube Studio.
"""
from __future__ import annotations

import datetime as dt
import re
from pathlib import Path

from . import hx, youtube
from .config import OUT_DIR, ROOT, load_channel, read_json

PUBLISHED = ROOT / "published"
THUMBS = ROOT / "thumbnails"          # committed: every thumbnail, and pending.json = videos still on YouTube's frame


def cfg() -> dict:
    return load_channel("human-experiment")


def _job(slug: str, script_name: str) -> tuple[str, Path]:
    job_id = f"{slug}-{Path(script_name).stem}"
    return job_id, OUT_DIR / job_id


def open_boxes(review: str) -> list[str]:
    return [ln.strip()[6:] for ln in review.splitlines() if ln.strip().startswith("- [ ]")]


def _record(job_id: str) -> Path:
    return PUBLISHED / f"{job_id}.md"


def video_id(job_id: str) -> str | None:
    p = _record(job_id)
    m = re.search(r"^YouTube video id: `([\w-]+)`", p.read_text(), re.M) if p.exists() else None
    return m.group(1) if m else None


def _playlist_ids() -> dict:
    """{title: id} of the channel's playlists."""
    svc, out, token = youtube._service(), {}, None
    while True:
        res = svc.playlists().list(part="snippet", mine=True, maxResults=50, pageToken=token).execute()
        out.update({p["snippet"]["title"]: p["id"] for p in res.get("items", [])})
        token = res.get("nextPageToken")
        if not token:
            return out


def upload(slug: str, script_name: str) -> str:
    c = cfg()
    job_id, job = _job(slug, script_name)
    if video_id(job_id):
        raise SystemExit(f"{job_id} is already uploaded as {video_id(job_id)} (see {_record(job_id)}).")
    problems, _ = hx.check(slug, script_name)
    if problems:
        raise SystemExit("Not uploading, `check` is blocking:\n  " + "\n  ".join(problems))
    meta = read_json(job / "metadata.json")
    video = next(job.glob(f"{slug}*.mp4"), None)
    if not video:
        raise SystemExit(f"No rendered video in {job}. Run `python -m studio make {slug} --script {script_name}`.")
    if not (job / "review.json").exists():
        raise SystemExit(f"No combined review yet: run `python -m studio review {slug} --script {script_name}`.")
    review = (job / "REVIEW.md").read_text()
    if "blocking:" in review:
        raise SystemExit(f"{job}/REVIEW.md lists blocking points (a draft made with --allow-review?). Render again.")
    youtube.check_channel(c["youtube"]["channel_id"])
    meta["description"] = (job / meta.get("description_file", "description.txt")).read_text()
    vid = youtube.upload(video, meta, c["youtube"], privacy="private")
    print(f"uploaded {video.name} as private: https://youtu.be/{vid}")
    srt = job / "captions.srt"
    if srt.exists():
        youtube.upload_captions(vid, srt)
    thumb = job / "thumbnail.png"
    if thumb.exists():
        keep_thumbnail(job_id, thumb)
        if not youtube.set_thumbnail(vid, thumb):  # never fails the upload; set later with `thumbnails retry`
            _pending(job_id, vid, add=True)
    ids = _playlist_ids()
    for title in c.get("episodes", {}).get(slug, []):
        if title in ids:
            youtube._service().playlistItems().insert(part="snippet", body={"snippet": {
                "playlistId": ids[title], "resourceId": {"kind": "youtube#video", "videoId": vid}}}).execute()
            print(f"  added to playlist {title}")
        else:
            print(f"  ! playlist {title} does not exist yet (run `python -m studio channel setup`)")
    from . import originality
    script, _ = hx.load(slug, script_name)
    originality.record(slug, script_name, script, vertical=script.get("format") == "short", video_id=vid)
    PUBLISHED.mkdir(exist_ok=True)
    head = (f"YouTube video id: `{vid}` · uploaded private {dt.datetime.now(dt.timezone.utc):%Y-%m-%d %H:%M} UTC · "
            f"https://studio.youtube.com/video/{vid}/edit\n\n"
            "Tick every box below (edit this file and commit) before `python -m studio publish`.\n\n")
    _record(job_id).write_text(head + review, encoding="utf-8")
    print(f"  checklist: {_record(job_id).relative_to(ROOT)} and history/originality.jsonl (commit both)")
    return vid


def keep_thumbnail(job_id: str, thumb: Path) -> Path:
    THUMBS.mkdir(exist_ok=True)
    dst = THUMBS / f"{job_id}.png"
    dst.write_bytes(thumb.read_bytes())
    return dst


def _pending(job_id: str, vid: str | None = None, *, add: bool) -> dict:
    import json
    p = THUMBS / "pending.json"
    rows = json.loads(p.read_text()) if p.exists() else {}
    if add:
        rows[job_id] = vid
    else:
        rows.pop(job_id, None)
    THUMBS.mkdir(exist_ok=True)
    p.write_text(json.dumps(rows, indent=2) + "\n")
    return rows


def retry_thumbnails() -> None:
    """After the channel is phone-verified: set every thumbnail still waiting in thumbnails/pending.json."""
    import json
    p = THUMBS / "pending.json"
    rows = json.loads(p.read_text()) if p.exists() else {}
    if not rows:
        print("no thumbnails waiting")
        return
    youtube.check_channel(cfg()["youtube"]["channel_id"])
    for job_id, vid in list(rows.items()):
        if youtube.set_thumbnail(vid, THUMBS / f"{job_id}.png"):
            _pending(job_id, add=False)
            print(f"  {job_id}: thumbnail set")
    print("commit thumbnails/pending.json")


def publish(slug: str, script_name: str, at: str | None = None) -> None:
    job_id, _ = _job(slug, script_name)
    vid = video_id(job_id)
    if not vid:
        raise SystemExit(f"{job_id} has not been uploaded (no {_record(job_id).relative_to(ROOT)}).")
    left = open_boxes(_record(job_id).read_text())
    if left:
        raise SystemExit("Not public: these boxes are not ticked yet:\n  " + "\n  ".join(left))
    youtube.check_channel(cfg()["youtube"]["channel_id"])
    # rule 7: "reviewed by a human" is added only now, when a person has ticked every box
    desc = (OUT_DIR / job_id / "description.txt").read_text()
    disc = read_json(OUT_DIR / job_id / "metadata.json")["disclosure"]
    if hx.HUMAN_REVIEWED not in desc:
        desc = desc.replace(disc, disc + " " + hx.HUMAN_REVIEWED)
        youtube.set_description(vid, desc)
    youtube.set_visibility(vid, "public", publish_at=at,
                           synthetic=cfg()["youtube"].get("contains_synthetic_media", True))
    print(f"https://youtu.be/{vid} " + (f"scheduled for {at}" if at else "is public"))


def setup() -> None:
    """Idempotent: description, keywords, country/language, banner, playlists."""
    c = cfg()
    youtube.check_channel(c["youtube"]["channel_id"])
    svc = youtube._service()
    about = (ROOT / "branding" / "about.txt").read_text().strip()
    banner = ROOT / "branding" / "banner.png"
    from googleapiclient.http import MediaFileUpload

    banner_url = svc.channelBanners().insert(media_body=MediaFileUpload(str(banner), mimetype="image/png")).execute()["url"]
    keywords = " ".join(f'"{k}"' if " " in k else k for k in c["keywords"])
    ch = svc.channels().list(part="brandingSettings", id=c["youtube"]["channel_id"]).execute()["items"][0]
    bs = ch["brandingSettings"]
    bs.setdefault("channel", {}).update({"description": about, "keywords": keywords,
                                         "defaultLanguage": c["youtube"]["default_language"]})
    bs.setdefault("image", {})["bannerExternalUrl"] = banner_url
    svc.channels().update(part="brandingSettings", body={"id": ch["id"], "brandingSettings": bs}).execute()
    print("channel description, keywords and banner set")
    have = _playlist_ids()
    for title, desc in c["playlists"].items():
        if title in have:
            continue
        svc.playlists().insert(part="snippet,status", body={
            "snippet": {"title": title, "description": desc, "defaultLanguage": "en"},
            "status": {"privacyStatus": "public"}}).execute()
        print(f"playlist created: {title}")
    print("Left for YouTube Studio: the avatar (branding/avatar.png) and, later, the channel trailer.")
