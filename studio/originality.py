"""Originality gate (STUDIO.md "Originality and monetisation", docs/ypp-plan.md rule 2).

A new video is compared with the channel's last 50 uploads (history/originality.jsonl, committed) and with its sister
scripts in the same episode folder (so the Shorts of one episode each tell a distinct story). Flagged when:
  - word 5-gram Jaccard similarity of the narration > 0.30 (quote cards are left out: a quote may recur);
  - title difflib ratio > 0.80;
  - the hook opens with the same first 6 words;
  - the same structure (sequence of visual types) was used by the last 2 videos of the same kind.
Findings block the upload like the quality gate, unless the script waives them ("qa_ok": {"originality": "why"}).
"""
from __future__ import annotations

import datetime as dt
import difflib
import json
import re
from pathlib import Path

from .config import ROOT

HISTORY = ROOT / "history" / "originality.jsonl"
LAST = 50
STRUCTURE_LAST = 10  # studio rule 2: shape repeats are checked against the last 10 videos


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9']+", text.lower().replace("*", ""))


def fingerprint(script: dict, *, job: str, kind: str) -> dict:
    from .hx import plain, scenes, shots
    flat = scenes(script)
    spoken = [plain(s["narration"]) for s in flat
              if s.get("narration") and not any(v.get("type") == "quote" for v in shots(s))]
    structure = []
    for s in flat:
        t = "+".join(v.get("type", "?") for v in shots(s))
        if not structure or structure[-1] != t:
            structure.append(t)
    first = next((plain(s["narration"]) for s in flat if s.get("narration")), "")
    shots_ = [v for s in flat for v in shots(s)]
    title = script.get("youtube_title", script.get("title", ""))
    last = shots_[-2] if shots_ and shots_[-1].get("type") == "end" and len(shots_) > 1 else (shots_[-1] if shots_ else {})
    return {"job": job, "kind": kind, "title": title,
            "angle": script.get("angle", ""), "narration": " ".join(spoken),
            "hook6": " ".join(_words(first)[:6]), "structure": structure,
            # studio rule 2: structure beyond the words
            "cold_open": [v.get("type") for v in shots_[:3]],
            "chapters": [c.get("title", "").lower() for c in script.get("chapters", [])],
            "ending": f"{last.get('type')}:{json.dumps(last.get('text') or last.get('left') or '', sort_keys=True)[:80]}",
            "music_seed": script.get("music_seed", 7),
            "title_shape": re.sub(r"[A-Za-z']+", "w", re.sub(r"\d+", "9", title))}


def _grams(text: str, n: int = 5) -> set:
    w = _words(text)
    return {tuple(w[i:i + n]) for i in range(len(w) - n + 1)}


def history() -> list[dict]:
    if not HISTORY.exists():
        return []
    return [json.loads(ln) for ln in HISTORY.read_text().splitlines() if ln.strip()][-LAST:]


def compare(fp: dict, others: list[dict]) -> list[str]:
    out = []
    mine = _grams(fp["narration"])
    for o in others:
        if o["job"] == fp["job"]:
            continue
        theirs = _grams(o["narration"])
        if mine and theirs:
            j = len(mine & theirs) / len(mine | theirs)
            if j > 0.30:
                out.append(f"narration overlaps {o['job']} (5-gram Jaccard {j:.2f} > 0.30)")
        r = difflib.SequenceMatcher(None, fp["title"].lower(), o["title"].lower()).ratio()
        if r > 0.80:
            out.append(f"title too close to {o['job']} ({r:.2f}): {o['title']!r}")
        if fp["hook6"] and fp["hook6"] == o.get("hook6"):
            out.append(f"hook opens like {o['job']}: {fp['hook6']!r}")
    slug = fp["job"].rsplit("-", 1)[0]
    other_eps = [o for o in others if o["job"].rsplit("-", 1)[0] != slug][-STRUCTURE_LAST:]
    for o in other_eps:  # studio rule 2: repeats of shape block, against the last 10 videos of other episodes
        if o.get("music_seed") == fp["music_seed"]:
            out.append(f"same music seed as {o['job']} ({fp['music_seed']}): vary the music")
        if o.get("cold_open") and o["cold_open"] == fp["cold_open"] and o["kind"] == fp["kind"]:
            out.append(f"cold open has the same shape as {o['job']} ({fp['cold_open']})")
        if o.get("ending") and o["ending"] == fp["ending"]:
            out.append(f"ends on the same image as {o['job']}")
        if o.get("title_shape") and o["title_shape"] == fp["title_shape"] and o["kind"] == fp["kind"]:
            out.append(f"title has the same shape as {o['title']!r}")
        if o.get("chapters") and len(o["chapters"]) > 2 and o["chapters"][1:] == fp["chapters"][1:]:
            out.append(f"same chapter sequence as {o['job']}")
        if difflib.SequenceMatcher(None, fp["angle"].lower(), o.get("angle", "").lower()).ratio() > 0.6:
            out.append(f"premise too close to {o['job']}: {o.get('angle', '')[:80]!r}")
    same_kind = [o for o in others if o["kind"] == fp["kind"] and o["job"] != fp["job"]][-2:]
    if len(same_kind) == 2 and all(o["structure"] == fp["structure"] for o in same_kind):
        out.append("same structure as the last 2 videos of this kind")
    return out


def check(slug: str, script_name: str, script: dict, *, vertical: bool) -> list[str]:
    from .hx import episode_dir
    job = f"{slug}-{Path(script_name).stem}"
    fp = fingerprint(script, job=job, kind="short" if vertical else "long")
    others = history()
    seen = {o["job"] for o in others}
    for p in sorted(episode_dir(slug).glob("*.json")):  # sister scripts not uploaded yet
        if p.name in ("ledger.json",) or p.name == script_name:
            continue
        sib = json.loads(p.read_text())
        if "chapters" not in sib:
            continue
        sjob = f"{slug}-{p.stem}"
        if sjob not in seen:
            others.append(fingerprint(sib, job=sjob, kind="short" if sib.get("format") == "short" else "long"))
    return [f"originality: {m}" for m in compare(fp, others)]


def record(slug: str, script_name: str, script: dict, *, vertical: bool, video_id: str = "") -> None:
    """After an upload: add the video to the history (one line per job; a re-upload replaces it)."""
    job = f"{slug}-{Path(script_name).stem}"
    fp = fingerprint(script, job=job, kind="short" if vertical else "long")
    fp.update({"video_id": video_id, "date": dt.date.today().isoformat()})
    rows = [o for o in (json.loads(ln) for ln in HISTORY.read_text().splitlines() if ln.strip())
            if o["job"] != job] if HISTORY.exists() else []
    rows.append(fp)
    HISTORY.parent.mkdir(exist_ok=True)
    HISTORY.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
