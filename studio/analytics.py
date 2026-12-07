"""The channel's own numbers from the YouTube Analytics API (read only), for the weekly review.

  python -m studio stats [--days 28] [--video ID]

Per video: views, watch time, average view duration and percentage, subscribers gained, likes. With --video: the
audience retention curve (share of viewers still watching at each 5% of the video). Needs the yt-analytics.readonly
permission in the YouTube token (`python -m studio auth youtube`).
"""
from __future__ import annotations

import datetime as dt

from . import youtube


def _analytics():
    from googleapiclient.discovery import build
    return build("youtubeAnalytics", "v2", credentials=youtube._credentials(), cache_discovery=False)


def _need_scope() -> None:
    if not youtube.has_scope(youtube.ANALYTICS_SCOPE):
        raise SystemExit("The YouTube token has no Analytics permission. Run `python -m studio auth youtube` on your "
                         "computer and put the new token in the YOUTUBE_TOKEN_JSON secret.")


def _titles(ids: list[str]) -> dict:
    out = {}
    for i in range(0, len(ids), 50):
        res = youtube._service().videos().list(part="snippet,contentDetails", id=",".join(ids[i:i + 50])).execute()
        for v in res.get("items", []):
            out[v["id"]] = (v["snippet"]["title"], v["contentDetails"]["duration"])
    return out


def report(days: int = 28) -> list[dict]:
    _need_scope()
    end = dt.date.today()
    start = end - dt.timedelta(days=days)
    metrics = "views,estimatedMinutesWatched,averageViewDuration,averageViewPercentage,subscribersGained,likes"
    res = _analytics().reports().query(ids="channel==MINE", startDate=start.isoformat(), endDate=end.isoformat(),
                                       metrics=metrics, dimensions="video", sort="-views", maxResults=50).execute()
    names = [h["name"] for h in res.get("columnHeaders", [])]
    rows = [dict(zip(names, r)) for r in res.get("rows", [])]
    titles = _titles([r["video"] for r in rows])
    for r in rows:
        r["title"], r["duration"] = titles.get(r["video"], ("?", "?"))
    return rows


def retention(video_id: str) -> list[tuple[float, float]]:
    _need_scope()
    res = _analytics().reports().query(ids="channel==MINE", startDate="2020-01-01", endDate=dt.date.today().isoformat(),
                                       metrics="audienceWatchRatio", dimensions="elapsedVideoTimeRatio",
                                       filters=f"video=={video_id}").execute()
    return [(r[0], r[1]) for r in res.get("rows", [])]


def print_report(days: int = 28, video: str | None = None) -> None:
    if video:
        curve = retention(video)
        print(f"Retention for {video} (share of the video -> share of viewers still watching):")
        for x, y in curve:
            if round(x * 100) % 5 == 0:
                print(f"  {x * 100:5.0f}%  {y * 100:5.1f}%  {'#' * int(y * 40)}")
        return
    rows = report(days)
    print(f"Last {days} days, {len(rows)} videos with views:")
    print(f"{'views':>7} {'watch min':>9} {'avg s':>6} {'avg %':>6} {'subs':>5} {'likes':>5}  video")
    for r in rows:
        print(f"{r['views']:>7} {r['estimatedMinutesWatched']:>9} {r['averageViewDuration']:>6} "
              f"{r['averageViewPercentage']:>6.1f} {r['subscribersGained']:>5} {r['likes']:>5}  "
              f"{r['video']} {r['duration']} {r['title'][:60]}")
