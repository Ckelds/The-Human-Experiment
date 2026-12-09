"""The Human Experiment: one episode script + its research ledger + the rights register -> a finished video and its
review package.

    check     fail-closed: every claim cited is verified and found in its paper; every narrated scene cites claims;
              every number said or shown is in a cited claim (or declared as computed); every asset is in the rights
              register with status ok/approved and an allowed licence; experiment diagrams carry an on-screen
              "Illustration" tag. Rendering and uploading refuse an episode that fails.
    voice     Kokoro narration per scene, word times measured by Whisper, captions with accent words.
    timeline  deterministic: scene and shot times come only from the script and the measured audio
              (timeline.json records the input hashes).
    mix       original music made in code (studio/music.py) under the voice, ducked while the voice speaks.
    render    Remotion (HXLong 1920x1080 / HXShort 1080x1920, 30 fps), loudness -14 LUFS, QC and a contact sheet.
    package   description (sources with DOIs, chapters, AI disclosure), captions.srt, REVIEW.md with the checklist,
              the claim map per scene and the rights report.

Script format (episodes/<slug>/<name>.json): chapters -> scenes. A scene has `narration` (*accent words*), `claims`
(ids in ledger.json) and `visual` (one shot) or `shots` (several; a shot with "at": "<word>" starts on that word).
A scene without narration needs `seconds`. A narrated scene without claims needs `no_claim` with a reason.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import re
import shutil
import subprocess
from pathlib import Path

import numpy as np
import soundfile as sf

from . import archive
from .config import ROOT, VIDEO_DIR, read_json, write_json

EPISODES = ROOT / "episodes"
OUT = ROOT / "out"
FPS = 30
# Not used by any of the owner's other channels (studio voice register); measured on the rule-6 clip: Whisper 96-100%.
VOICE = {"voice": "af_sarah:0.6+bf_emma:0.4", "speed": 0.95}
CHAPTER_WORDS = "ONE TWO THREE FOUR FIVE SIX SEVEN EIGHT NINE TEN".split()
SCENE_GAP = 0.28
CHAPTER_GAP = 0.85
LEAD = 0.12
MUSIC_LEVEL = 0.20
MUSIC_SOLO = 0.5
MUSIC_ASSET = "music_original_bed"
SHORT_HOLD_BLOCKS_FROM = dt.date(2026, 12, 14)  # first week: Short holds over 5 s are flagged, not blocking
SHOT_TYPES = {"lines", "room", "grid", "bars", "stat", "paper", "split", "duo", "myth", "timeline", "words", "question",
              "title", "end", "pair", "pose", "verdict", "gauge", "meeting", "scoreboard"}
DIAGRAMS = {"lines", "room", "pair", "pose", "meeting", "scoreboard"}          # drawings of an experiment: always tagged "Illustration" on screen
DATA_SHOTS = {"lines", "room", "pair", "pose", "verdict", "gauge", "meeting", "scoreboard", "grid", "bars", "stat", "paper", "split", "myth", "timeline", "duo", "words"}
LICENCES_OK = {"pd", "cc0", "cc-by", "original", "pexels", "pixabay"}
ADVICE = re.compile(r"\byou should\b|\byou must\b|\btry this\b|\bhere'?s how to\b|\bthe secret\b|\bhack\b", re.I)
HUMAN_REVIEWED = "A person reviewed the video before it was published."

# Studio rule 3 (no template lines): phrases that make videos sound mass-produced. Checked in narration and on screen.
CLICHES = re.compile(r"this is the story of|did not live to see|didn't live to see|and so can you|and so could you|"
                     r"little did (?:they|he|she) know|buckle up|let'?s dive in|in this video,? (?:we|i|you)(?:'ll| will| are going to)|smash that|"
                     r"but here'?s the (?:kicker|thing)|you won'?t believe|changed everything forever|the rest is history",
                     re.I)
TEASER = re.compile(r"watch the full|full (?:video|episode)|link in|part (?:two|2)|stay tuned|subscribe|find out (?:more|why|how)|"
                    r"to be continued|coming soon", re.I)


def disclosure(script: dict) -> str:
    """Studio rule 7: the AI disclosure says what this video actually contains (never a model or vendor name)."""
    types = {v.get("type") for sc in scenes(script) for v in shots(sc)}
    parts = ["Made with AI assistance: the narration is an AI voice and the animations were made in code."]
    if types & {"lines", "room", "pose"}:
        parts.append("Diagrams of experiments and postures are illustrations, not footage of the studies.")
    if "pair" in types:
        parts.append("The people shown are fictional characters, not study participants.")
    if any(a not in (MUSIC_ASSET,) for a in used_assets(script)):
        parts.append("Licensed images or clips are credited above and do not show study participants.")
    parts.append("Every claim was checked against the papers listed above.")
    return " ".join(parts)


# ------------------------------------------------------------------ loading

def episode_dir(slug: str) -> Path:
    d = EPISODES / slug
    if not d.is_dir():
        raise SystemExit(f"No episode folder {d}")
    return d


def load(slug: str, script_name: str) -> tuple[dict, dict]:
    d = episode_dir(slug)
    return read_json(d / script_name), read_json(d / "ledger.json")


def scenes(script: dict) -> list[dict]:
    out = []
    for ci, ch in enumerate(script["chapters"]):
        for si, sc in enumerate(ch["scenes"]):
            out.append({**sc, "chapter": ci, "chapter_title": ch.get("title", ""), "first_in_chapter": si == 0})
    return out


def shots(scene: dict) -> list[dict]:
    if scene.get("shots"):
        return scene["shots"]
    return [scene["visual"]] if scene.get("visual") else []


def plain(text: str) -> str:
    return text.replace("*", "")


def used_assets(script: dict) -> list[str]:
    found = [MUSIC_ASSET] if script.get("music", True) else []

    def walk(o):
        if isinstance(o, dict):
            for k, v in o.items():
                if k == "asset" and isinstance(v, str) and v not in found:
                    found.append(v)
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    walk(script)
    return found


# ------------------------------------------------------------------ numbers

_NUM_WORDS = {w: i for i, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
    "seventeen eighteen nineteen".split())}
_NUM_WORDS.update({"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80,
                   "ninety": 90})
_SCALES = {"hundred": 100, "thousand": 1000, "million": 1_000_000}
_TRIVIAL = set(range(0, 4))


def numbers_in(text: str) -> set[int]:
    """Every number in a text, as digits ("36.8" gives 36 and 8) or words ("thirty-five")."""
    t = plain(str(text)).lower().replace("-", " ").replace("–", " ")
    t = re.sub(r"\ba (hundred|thousand|million)\b", r"one \1", t)
    nums = {int(x.replace(",", "")) for x in re.findall(r"\d[\d,]*", t)}
    cur, total, active = 0, 0, False
    for tok in re.findall(r"[a-z]+|\d+|[^\sa-z\d]", t) + ["."]:
        if tok in _NUM_WORDS:
            cur += _NUM_WORDS[tok]
            active = True
        elif tok in _SCALES and active:
            if _SCALES[tok] == 100:
                cur *= 100
            else:
                total += cur * _SCALES[tok]
                cur = 0
        elif tok == "and" and active:
            continue
        else:
            if active:
                nums.add(total + cur)
            cur, total, active = 0, 0, False
    return nums


def claim_numbers(c: dict) -> set[int]:
    nums = set()
    for s in c.get("evidence", []) + c.get("caveat_evidence", []) + [c.get("reading", "")]:
        nums |= numbers_in(s)
    nums |= {int(k) for k in c.get("computed", {})}
    return nums


_SKIP_KEYS = {"type", "asset", "at", "color", "icon", "label", "source", "source_id", "move", "fit", "rightAt", "paperAt",
              "groupAt", "truthAt", "delays", "delay", "step", "stagger", "spread", "size", "standard", "options", "correct", "group",
              "n", "subject", "upto", "max", "decimals", "captions", "highlight", "showQuestion", "pick", "pickAt", "stampAt", "barsAt", "conf", "actual", "noteAt", "ok", "pose", "from", "before", "after", "moveAt", "who", "len", "star", "starAt", "focus", "revealAt", "captionAt", "kind"}


def shot_texts(v: dict) -> list[str]:
    """Everything a shot shows as text or as a number (so on-screen numbers are checked like spoken ones)."""
    out = []

    def walk(o, key=""):
        if isinstance(o, dict):
            for k, x in o.items():
                if k not in _SKIP_KEYS:
                    walk(x, k)
        elif isinstance(o, list):
            for x in o:
                walk(x, key)
        elif isinstance(o, str):
            out.append(o)
        elif isinstance(o, (int, float)) and key in ("value",):
            out.append(str(o))
    walk(v)
    if v.get("type") == "grid":
        out += [str(g["n"]) for g in v.get("groups", [])]
    return out


# ------------------------------------------------------------------ check

def check(slug: str, script_name: str, *, refresh: bool = False) -> tuple[list[str], list[str]]:
    """(problems, warnings). Problems block rendering and uploading; warnings go into REVIEW.md."""
    d = episode_dir(slug)
    if refresh:
        from . import ledger
        ledger.check(d / "ledger.json")
    script, led = load(slug, script_name)
    claims = {c["id"]: c for c in led["claims"]}
    problems, warnings = [], []
    if len(str(script.get("angle", "")).split()) < 8:
        problems.append("script has no `angle`: one sentence (8+ words) saying what this video shows that no other does")
    for k in ("title", "youtube_title", "description_intro"):
        if not script.get(k):
            problems.append(f"script has no `{k}`")
    first = next((sc for sc in scenes(script) if sc.get("narration")), {})
    if "?" not in first.get("narration", ""):
        problems.append("the hook (first narrated scene) must ask the video's question")
    for i, sc in enumerate(scenes(script)):
        where = f"scene {i} (chapter {sc['chapter']})"
        if not sc.get("narration") and not sc.get("seconds"):
            problems.append(f"{where}: no narration and no `seconds`")
        if not shots(sc):
            problems.append(f"{where}: no visual")
        for v in shots(sc):
            if v.get("type") not in SHOT_TYPES:
                problems.append(f"{where}: unknown shot type {v.get('type')!r}")
            if v.get("type") == "paper" and v.get("source_id") not in led["sources"]:
                problems.append(f"{where}: paper card needs `source_id` from the ledger")
            if v.get("label") and v.get("type") in DIAGRAMS and "illustration" not in v["label"].lower():
                problems.append(f"{where}: an experiment diagram must say 'Illustration' on screen")
        cited = sc.get("claims", [])
        if sc.get("narration") and not cited and not sc.get("no_claim"):
            problems.append(f"{where}: narrated scene cites no claim (add `claims` or `no_claim` with a reason)")
        if sc.get("no_claim"):
            warnings.append(f"{where}: no claim cited ({sc['no_claim']})")
        for cid in cited:
            c = claims.get(cid)
            if not c:
                problems.append(f"{where}: unknown claim {cid}")
            elif c.get("status") != "verified":
                problems.append(f"{where}: claim {cid} is {c.get('status')}, not verified")
            elif c.get("checked") != "found":
                problems.append(f"{where}: claim {cid} evidence {c.get('checked', 'never checked')} in its source "
                                "(run research-check)")
        allowed = set().union(*[claim_numbers(claims[c]) for c in cited if c in claims]) if cited else set()
        computed = {int(k): why for k, why in sc.get("computed", {}).items()}
        for n, why in computed.items():
            warnings.append(f"{where}: {n} is computed ({why}); check the sum")
        texts = [("narration", sc.get("narration", ""))] + [(f"{v.get('type')} card", t) for v in shots(sc)
                                                             for t in shot_texts(v)]
        for what, text in texts:
            for n in sorted(numbers_in(text) - _TRIVIAL - set(computed) - allowed):
                problems.append(f"{where}: the number {n} in the {what} {plain(text)[:60]!r} is in none of its claims")
            if what == "narration" and ADVICE.search(text):
                problems.append(f"{where}: sounds like advice ({ADVICE.search(text).group(0)!r}); the narrator reports "
                                "findings, never tells viewers what to do")
    flat = scenes(script)
    for i, sc in enumerate(flat):
        for text in [sc.get("narration", "")] + [t for v in shots(sc) for t in shot_texts(v)]:
            m = CLICHES.search(plain(text))
            if m:
                problems.append(f"scene {i}: template line {m.group(0)!r} (studio rule 3)")
        for v in shots(sc):
            if v.get("type") == "words" and any(str(x).lower().startswith(("you ", "your ")) for x in
                                                (v["text"] if isinstance(v["text"], list) else [v["text"]])):
                problems.append(f"scene {i}: second-person lesson card {v['text']!r} (studio rule 3)")
    cold = [sc for sc in flat if sc["chapter"] == 0][:3]
    if sum(plain(sc.get("narration", "")).count("?") for sc in cold) > 3:
        problems.append("cold open stacks more than three questions (studio rule 3)")
    ends = [[sc for sc in flat if sc["chapter"] == c and sc.get("narration")] for c in range(len(script["chapters"]))]
    ends = [e[-1]["narration"].strip() for e in ends if e]
    if len(ends) >= 3 and all(e.endswith("?") for e in ends[:-1]):
        problems.append("every chapter ends on a question (studio rule 3)")
    if script.get("format") == "short":
        narrated = [sc for sc in flat if sc.get("narration")]
        last, before = plain(narrated[-1]["narration"]), plain(narrated[-2]["narration"]) if len(narrated) > 1 else ""
        if TEASER.search(last) or TEASER.search(before):
            problems.append("the Short ends on a teaser line (studio rule 6)")
        if last.strip().endswith("?") and (before.strip().endswith("?") or len(last.split()) > 8):
            problems.append("the Short must pay off before its closing loop question: the line before it must be an "
                            "answer and the loop question at most 8 words (studio rule 6)")
    from . import money
    for i, sc in enumerate(scenes(script)):
        for sent in money.unconverted(plain(sc.get("narration", ""))):
            problems.append(f"scene {i}: a non-USD amount without its US-dollar figure: {sent[:90]!r}")
    reg = archive.registry()["assets"]
    for aid in used_assets(script):
        a = reg.get(aid)
        if not a:
            problems.append(f"asset {aid}: not in the rights register (assets/registry.json)")
            continue
        if a.get("license_code") not in LICENCES_OK:
            problems.append(f"asset {aid}: licence {a.get('license')!r} is not allowed")
        if a["status"] not in ("ok", "approved"):
            problems.append(f"asset {aid}: status {a['status']} ({a.get('status_reason', '')[:100]})")
        if a.get("license_code") in ("pexels", "pixabay"):
            if a["status"] != "approved":
                problems.append(f"asset {aid}: stock needs a human approval")
            if a.get("content_id") != "clear":
                problems.append(f"asset {aid}: stock needs a clean Content ID check (private upload) first")
        if a.get("kind") in ("photo", "film"):  # studio rule 5
            px = a.get("px") or [a.get("width"), a.get("height")]
            if not all(px) or min(px) < 1080:
                problems.append(f"asset {aid}: below 1080 px on the short side, not usable full screen")
            if not a.get("date"):
                problems.append(f"asset {aid}: no date (give the period date or 'date unknown')")
        if a.get("generated") is None and not archive.local_path(aid, a).exists():
            problems.append(f"asset {aid}: not downloaded (run fetch)")
    return problems, warnings


# ------------------------------------------------------------------ voice and timeline

def voice(job: Path, script: dict) -> dict:
    from . import align, tts
    flat = scenes(script)
    segs, seg_scene = [], []
    for i, sc in enumerate(flat):
        if sc.get("narration"):
            speed = sc.get("speed") or script.get("speed")  # a whole script may run slower (documentaries)
            segs.append({"narration": sc["narration"], "kind": "scene", **({"speed": speed} if speed else {})})
            seg_scene.append(i)
    for k, i in enumerate(seg_scene):
        nxt = seg_scene[k + 1] if k + 1 < len(seg_scene) else len(flat)
        silent = sum(float(flat[j].get("seconds", 0)) for j in range(i + 1, nxt))
        new_chapter = nxt < len(flat) and any(flat[j]["first_in_chapter"] for j in range(i + 1, nxt + 1))
        segs[k]["pause_after"] = silent + float(flat[i].get("hold", 0)) + (CHAPTER_GAP if new_chapter else SCENE_GAP)
    wav = job / "voice.wav"
    tts.PRONOUNCE = dict(script.get("pronounce", {}))
    timings = tts.synthesize(segs, VOICE["voice"], VOICE["speed"], wav)
    timings = align.refine(wav, timings)
    for k, _ in enumerate(segs):
        inside = False
        for w in [w for w in timings["words"] if w["segment"] == k]:
            t = w["text"]
            starts, ends = t.startswith("*") or "*" in t[:2], t.rstrip(".,;:!?\"'").endswith("*")
            w["key"] = inside or starts
            if starts and not ends:
                inside = True
            if ends:
                inside = False
            w["text"] = t.replace("*", "")
    timings["seg_scene"] = seg_scene
    timings["names"] = name_check(script, segs, timings)
    return timings


def name_check(script: dict, segs: list[dict], timings: dict) -> list[str]:
    """Owner rule: names said right. A name (the script's `names` and `pronounce`, the shared SAY_AS list) that
    Whisper heard neither as written nor as its respelling goes into REVIEW.md as "check pronunciation"."""
    from . import tts
    say = {**script.get("pronounce", {}), **tts.SAY_AS}
    names = set(say) | set(script.get("names", []))
    norm = lambda x: re.sub(r"[^a-z]", "", x.lower())
    out = []
    for k, seg in enumerate(segs):
        heard = norm(timings["segments"][k].get("heard", ""))
        for name in sorted(names):
            if re.search(r"(?<!\w)" + re.escape(name) + r"(?!\w)", plain(seg["narration"]), re.I) and heard \
                    and norm(name) not in heard and norm(say.get(name, name)) not in heard:
                out.append(f"check pronunciation: {name!r} at {_ts(timings['segments'][k]['start'])} "
                           f"(Whisper heard {timings['segments'][k].get('heard', '')[:70]!r})")
    return out


def timeline(script: dict, timings: dict, end_extra: float = 0.0) -> list[dict]:
    flat = scenes(script)
    seg_of = {s: k for k, s in enumerate(timings["seg_scene"])}
    segs = timings["segments"]
    out = []
    for i, sc in enumerate(flat):
        if i in seg_of:
            start = max(0.0, segs[seg_of[i]]["start"] - LEAD)
        else:
            prev = [seg_of[j] for j in range(i) if j in seg_of]
            start = (segs[prev[-1]]["end"] + 0.25) if prev else 0.0
            if out and out[-1]["silent"]:
                start = out[-1]["start"] + float(flat[i - 1].get("seconds", 0))
        out.append({"index": i, "start": round(start, 3), "silent": i not in seg_of})
    total = timings["duration"] + end_extra
    for k, s in enumerate(out):
        s["end"] = out[k + 1]["start"] if k + 1 < len(out) else round(total, 3)
    return out


def place_shots(scene: dict, words: list[dict]) -> list[tuple[float, float]]:
    shots_, a, b = scene["shots"], scene["start"], scene["end"]
    starts: list[float | None] = [a] + [None] * (len(shots_) - 1)
    inside = [w for w in words if a - 0.2 <= w["start"] < b]
    cursor = 0
    for k, sh in enumerate(shots_[1:], start=1):
        want = re.sub(r"[^a-z0-9']", "", str(sh.get("at", "")).lower())
        if not want:
            continue
        for j in range(cursor, len(inside)):
            if re.sub(r"[^a-z0-9']", "", inside[j]["text"].lower()) == want:
                starts[k] = max(a, inside[j]["start"] - LEAD)
                cursor = j + 1
                break
    k = 0
    while k < len(starts):
        if starts[k] is None:
            j = k
            while j < len(starts) and starts[j] is None:
                j += 1
            lo, hi = starts[k - 1], (starts[j] if j < len(starts) else b)
            for i in range(k, j):
                starts[i] = lo + (hi - lo) * (i - k + 1) / (j - k + 1)
            k = j
        k += 1
    ends = starts[1:] + [b]
    return [(round(x, 3), round(y, 3)) for x, y in zip(starts, ends)]


# ------------------------------------------------------------------ music

def _moving_mean(x: np.ndarray, win: int) -> np.ndarray:
    c = np.concatenate([[0.0], np.cumsum(x, dtype=np.float64)])
    i = np.arange(len(x))
    lo = np.clip(i - win // 2, 0, len(x))
    hi = np.clip(i + win // 2 + 1, 0, len(x))
    return (c[hi] - c[lo]) / (hi - lo)


def mix(job: Path, script: dict, tl: list[dict], duration: float, *, vertical: bool, props: dict | None = None) -> tuple[Path, str]:
    """Original code-made music under the voice; returns the mix and the music file's SHA-256 (rights report)."""
    from . import music
    sr = 48000
    seed = int(script.get("music_seed", 7))
    bed_path = music.bed(duration + 1.0, job / "music_bed.wav", seed=seed)
    sha = hashlib.sha256(bed_path.read_bytes()).hexdigest()
    bed, _ = sf.read(bed_path, dtype="float32")
    bed = bed.mean(axis=1) if bed.ndim > 1 else bed
    gain = np.full(len(bed), MUSIC_LEVEL, dtype=np.float32)
    for s in tl:
        if s["silent"]:
            gain[int(s["start"] * sr):int(s["end"] * sr)] = MUSIC_SOLO
    gain = _moving_mean(gain, int(0.6 * sr)).astype(np.float32)
    gain[: int(0.8 * sr)] *= np.linspace(0.4, 1, int(0.8 * sr)) if not vertical else 1  # a Short starts at full level
    tail = int((4.0 if not vertical else 0.25) * sr)
    end_i = int(duration * sr)
    gain[end_i - tail:end_i] *= np.linspace(1, 0, tail)
    gain[end_i:] = 0
    music_path = job / "music.wav"
    sf.write(music_path, (bed * gain)[:end_i], sr)
    # sound effects on reveals (studio/sfx.py), varied per video by the music seed
    from . import sfx
    fx = sfx.track(props, duration, seed) if props else np.zeros(int(duration * sr))
    sf.write(job / "sfx.wav", fx.astype(np.float32), sr)
    out = job / "mix.wav"
    subprocess.run([
        "ffmpeg", "-y", "-loglevel", "error", "-i", str(job / "voice.wav"), "-i", str(music_path), "-i", str(job / "sfx.wav"),
        "-filter_complex",
        f"[0:a]aresample={sr},apad=whole_dur={duration:.3f},asplit=2[v][sc];"
        "[1:a][sc]sidechaincompress=threshold=0.02:ratio=6:attack=40:release=450:makeup=1[m];"
        "[v][m][2:a]amix=inputs=3:duration=longest:normalize=0[out]",
        "-map", "[out]", "-ar", str(sr), "-ac", "2", str(out)], check=True)
    return out, sha


# ------------------------------------------------------------------ props

def source_chip(claim_ids: list[str], led: dict) -> str:
    claims = {c["id"]: c for c in led["claims"]}
    parts, seen = [], set()
    for cid in claim_ids:
        c = claims.get(cid)
        if not c or c["source"] in seen:
            continue
        seen.add(c["source"])
        loc = re.split(r"[;(]", c.get("locator", ""))[0].strip()
        parts.append(f"{led['sources'][c['source']]['short']} · {loc}" if loc else led["sources"][c["source"]]["short"])
    return "   ".join(parts[:2])


def build_props(script: dict, led: dict, timings: dict, tl: list[dict], job_id: str, *, vertical: bool,
                end_extra: float = 0.0) -> dict:
    from .tts import caption_groups
    flat = scenes(script)
    out_scenes = []
    for s in tl:
        sc = flat[s["index"]]
        vis = []
        for v in shots(sc):
            v = dict(v)
            if v["type"] in DIAGRAMS:
                v["label"] = v.get("label") or "Illustration · not footage of the study"
            if v["type"] == "paper":
                src = led["sources"][v["source_id"]]
                v.setdefault("authors", src["authors"])
                v.setdefault("year", src["year"])
                v.setdefault("title", src["title"])
                v.setdefault("journal", src["journal"])
            if v["type"] == "title":
                v["title"] = v.get("title") or sc["chapter_title"]
                v["kicker"] = v.get("kicker") or f"CHAPTER {CHAPTER_WORDS[sc['chapter'] - 1]}"
            if v["type"] in DATA_SHOTS and "source" not in v and sc.get("claims"):
                v["source"] = source_chip(sc["claims"], led)
            if v.get("source") == "":
                v.pop("source")
            vis.append(v)
        scene = {"start": s["start"], "end": s["end"], "chapter": sc["chapter"], "shots": vis, "silent": s["silent"]}
        for v, (a0, b0) in zip(vis, place_shots(scene, timings["words"])):
            v["start"], v["end"] = a0, b0
        out_scenes.append(scene)
    caps = [{"start": g["start"], "end": g["end"],
             "words": [{"text": w["text"], "start": w["start"], "end": w["end"], "key": w.get("key", False)} for w in g["words"]]}
            for g in caption_groups(timings["words"], max_words=3 if vertical else 6)]
    chapters = []
    for s in tl:
        sc = flat[s["index"]]
        if sc["first_in_chapter"]:
            chapters.append({"title": sc["chapter_title"] or "Introduction", "start": s["start"]})
    duration = timings["duration"] + end_extra
    return {"fps": FPS, "durationInFrames": int(round(duration * FPS)), "audio": f"jobs/{job_id}/mix.wav",
            "title": script["title"], "scenes": out_scenes, "captions": caps, "chapters": chapters}


# ------------------------------------------------------------------ render and QC

def render(job: Path, props: dict, job_id: str, composition: str) -> Path:
    from .render import _browser_args
    public_job = VIDEO_DIR / "public" / "jobs" / job_id
    public_job.mkdir(parents=True, exist_ok=True)
    shutil.copy(job / "mix.wav", public_job / "mix.wav")
    props_path = job / "props.json"
    write_json(props_path, props)
    raw = job / "raw.mp4"
    cmd = ["npx", "remotion", "render", "src/index.ts", composition, str(raw), f"--props={props_path}",
           "--codec=h264", "--crf=18", "--log=error", "--concurrency=4", *_browser_args()]
    try:
        subprocess.run(cmd, cwd=VIDEO_DIR, check=True)
    finally:
        shutil.rmtree(public_job, ignore_errors=True)
    final = job / "final.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(raw), "-af", "loudnorm=I=-14:TP=-1.5:LRA=11",
                    "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart", str(final)],
                   check=True)
    raw.unlink(missing_ok=True)
    return final


def qc(video: Path, job: Path, size: tuple[int, int], every: float) -> list[str]:
    probe = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json",
                                       str(video)], capture_output=True, text=True, check=True).stdout)
    v = next((s for s in probe["streams"] if s["codec_type"] == "video"), None)
    a = next((s for s in probe["streams"] if s["codec_type"] == "audio"), None)
    dur = float(probe["format"]["duration"])
    problems = []
    if not v or (int(v["width"]), int(v["height"])) != size:
        problems.append(f"video is not {size[0]}x{size[1]}")
    if v and v.get("r_frame_rate") != "30/1":
        problems.append(f"frame rate {v.get('r_frame_rate')} (want 30)")
    if not a:
        problems.append("no audio stream")
    r = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(video), "-af", "ebur128=peak=true", "-f", "null", "-"],
                       capture_output=True, text=True)
    m = re.findall(r"I:\s+(-?[\d.]+) LUFS", r.stderr)
    if m and not -16 <= float(m[-1]) <= -12:
        problems.append(f"integrated loudness {m[-1]} LUFS (target -14)")
    frames = job / "frames"
    shutil.rmtree(frames, ignore_errors=True)
    frames.mkdir()
    t = 0.5
    while t < dur - 0.2:
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{t:.2f}", "-i", str(video), "-frames:v", "1",
                        "-vf", "scale=480:-1", str(frames / f"f_{t:07.1f}s.jpg")], check=True)
        t += every
    _contact_sheets(frames, job, cols=8 if size[0] < size[1] else 6)
    return problems


def _contact_sheets(frames: Path, job: Path, cols: int, per_sheet: int = 48) -> None:
    from PIL import Image, ImageDraw
    files = sorted(frames.glob("f_*.jpg"))
    for k in range(0, len(files), per_sheet):
        ims = [Image.open(f) for f in files[k:k + per_sheet]]
        w, h = 240, int(ims[0].height * 240 / ims[0].width)
        rows = (len(ims) + cols - 1) // cols
        sheet = Image.new("RGB", (cols * w, rows * (h + 18)), "black")
        d = ImageDraw.Draw(sheet)
        for i, (im, f) in enumerate(zip(ims, files[k:k + per_sheet])):
            x, y = (i % cols) * w, (i // cols) * (h + 18)
            sheet.paste(im.resize((w, h)), (x, y + 18))
            d.text((x + 4, y + 3), f.stem[2:], fill=(200, 200, 200))
        sheet.save(job / f"contact-{k // per_sheet + 1}.jpg", quality=82)


# ------------------------------------------------------------------ quality gate

def _ts(t: float) -> str:
    t = int(t)
    return f"{t // 60}:{t % 60:02d}"


def quality(script: dict, props: dict, *, vertical: bool) -> list[str]:
    waived = script.get("qa_ok", {})
    out: list[tuple[str, str]] = []
    placed = [(sh["type"], sh["start"], sh["end"], sh) for sc in props["scenes"] for sh in sc["shots"]]
    total = props["durationInFrames"] / props["fps"]
    words = [w for c in props["captions"] for w in c["words"]]
    if words and words[0]["start"] > 0.8:
        out.append(("hook", f"the first word comes at {words[0]['start']:.1f} s"))
    hold = 5.0 if vertical else 9.0
    for ty, a, b, sh in placed:
        # a card that reveals something new part-way (staged bars, legend lines, the second half of a split) counts as
        # two pictures: it may stay up to twice as long
        staged = (sh.get("stagger", 0) >= 1 or len(sh.get("delays", [])) > 1 and max(sh["delays"]) >= 1.5
                  or sh.get("rightAt", 99) < b - a - 1 or ty == "duo"
                  or ty == "pair" and (sh.get("pick") is not None or any((sh.get(k) or {}).get("stamp") for k in ("left", "right")))
                  or ty == "verdict" and 1.5 <= max((r.get("at", 0) for r in sh.get("rows", [])), default=0) < b - a
                  or ty == "pose" and len(sh.get("poses", [])) > 1
                  or ty == "pair" and max((sh.get(k) or {}).get("at", 0) for k in ("left", "right")) >= 1.5
                  or ty == "meeting" and max([bt.get("at", 0) for bt in sh.get("beats", [])] + [sh.get("starAt", 0) if sh.get("starAt", 0) < 60 else 0]) >= 1.5
                  or ty == "scoreboard" and (1.5 <= sh.get("revealAt", 0) or any(r.get("stamp") for r in sh.get("rows", [])))
                  or ty == "gauge" and (sh.get("moveAt", 0) >= 1.5 or sh.get("stamp")))
        if ty != "end" and b - a > hold * (2 if staged else 1) + 0.25:
            # owner rule: 5 s holds on Shorts are only flagged (REVIEW.md) during the first week, not blocking
            rule = "hold-flag" if vertical and dt.date.today() < SHORT_HOLD_BLOCKS_FROM else "hold"
            out.append((rule, f"{ty} card stays {b - a:.1f} s at {_ts(a)} (max {hold:.0f} s): split it"))
    strip = lambda sh: {k: v for k, v in sh.items() if k not in ("start", "end", "at", "source", "label")}
    for (t1, a1, _, s1), (t2, a2, _, s2) in zip(placed, placed[1:]):
        if strip(s1) == strip(s2):
            out.append(("repeat", f"the same {t1} visual twice in a row at {_ts(a2)}"))
    edges = [(0.0, 0.0)] + sorted((w["start"], w["end"]) for w in words) + [(total, total)]
    for (_, g0), (g1, _) in zip(edges, edges[1:]):
        if g1 - g0 > 6.0 and not any(ty == "end" for ty, a, b, _ in placed if a < g1 and b > g0):
            out.append(("silence", f"{g1 - g0:.1f} s without narration at {_ts(g0)}"))
    if vertical:
        if not 115 <= total <= 155:
            out.append(("length", f"the Short is {total:.1f} s (target 120-150 s)"))
        if placed and placed[-1][0] == "end":
            out.append(("loop", "the Short ends on an end card; end on the line that loops to the start"))
    else:
        if total >= 15 * 60:
            out.append(("length", f"{total / 60:.1f} min: an unverified channel cannot upload over 15:00"))
        elif not 8 * 60 <= total <= 12 * 60 + 30:
            out.append(("length", f"{total / 60:.1f} min (target 8-12)"))
    title = script.get("youtube_title", script["title"])
    if len(title) > 70:
        out.append(("title", f"title is {len(title)} characters"))
    return [f"quality ({r}): {msg}" for r, msg in out if r not in waived]


def flags(q: list[str]) -> tuple[list[str], list[str]]:
    """(blocking, review marks): hold-flag findings are marks only."""
    return [x for x in q if "(hold-flag)" not in x], [x for x in q if "(hold-flag)" in x]


# ------------------------------------------------------------------ description and review package

def describe(script: dict, led: dict, props: dict, *, short: bool) -> str:
    lines = [script["description_intro"].strip()]
    if not short and len(props["chapters"]) >= 3:
        lines += ["", "Chapters"]
        for i, c in enumerate(props["chapters"]):
            lines.append(f"{_ts(0 if i == 0 else c['start'])} {c['title']}")
    used = []
    claims = {c["id"]: c for c in led["claims"]}
    for sc in scenes(script):
        for cid in sc.get("claims", []):
            s = claims[cid]["source"]
            if s not in used:
                used.append(s)
    lines += ["", "Sources (every claim in this video is checked against these papers)"]
    for s in used:
        src = led["sources"][s]
        lines.append(f"• {src['citation']} https://doi.org/{src['doi']}")
    if script.get("corrections_note"):
        lines += ["", script["corrections_note"]]
    lines += ["", "Music: original, made for this channel.", "", disclosure(script)]
    if script.get("hashtags"):  # accents stripped (NFKD): YouTube hashtags break on them
        import unicodedata
        tags = ["".join(ch for ch in unicodedata.normalize("NFKD", h) if not unicodedata.combining(ch)) for h in script["hashtags"]]
        lines += ["", " ".join(tags)]
    text = "\n".join(lines).strip() + "\n"
    if len(text) > 5000:
        raise SystemExit(f"Description is {len(text)} characters; YouTube allows 5000.")
    return text


CHECKLIST = [
    ("Every claim verified in the paper's full text (ledger, research-check)", "ledger"),
    ("Every number said or shown traces to a claim or a declared computation", "numbers"),
    ("Every asset in the rights register, licence allowed, status ok/approved (no SA/NC/ND)", "rights"),
    ("No stock or third-party media, or each item approved and Content ID clear after a private test upload", "stock"),
    ("Experiment diagrams labelled 'Illustration'; no stock person shown as a participant", "labels"),
    ("Description: sources with DOIs, chapters (long), AI disclosure", "description"),
    ("Watched once with sound: voice pace, music level, captions in sync, no screen shake", None),
    ("The narration reports findings and their limits; no diagnosis, no advice, no overclaiming", None),
    ("YouTube Studio: upload private, altered/synthetic content disclosure on, Checks (copyright) clean", None),
]


def review_md(script: dict, led: dict, props: dict, problems: list[str], warnings: list[str], description: str,
              video: Path, rights: list[dict], *, vertical: bool) -> str:
    claims = {c["id"]: c for c in led["claims"]}
    flags = {
        "ledger": all(claims[c].get("checked") == "found" for sc in scenes(script) for c in sc.get("claims", [])),
        "numbers": not any("number" in p for p in problems),
        "rights": all(r["status"] in ("ok", "approved") and r["license_code"] in LICENCES_OK for r in rights),
        "stock": all(r["license_code"] not in ("pexels", "pixabay") or r.get("content_id") == "clear" for r in rights),
        "labels": not any("Illustration" in p for p in problems),
        "description": "https://doi.org/" in description and "AI assistance" in description and HUMAN_REVIEWED not in description,
    }
    dur = props["durationInFrames"] / props["fps"]
    lines = [f"# REVIEW: {script['title']} ({'Short' if vertical else 'documentary'})", "",
             f"Rendered {dt.datetime.now().strftime('%Y-%m-%d %H:%M')} · `{video.name}` · {dur:.1f} s "
             f"({_ts(dur)}) · contact sheets `contact-*.jpg`, frames in `frames/`", "",
             "Nothing is uploaded until a human ticks every box.", "", "## Checklist", ""]
    for text, key in CHECKLIST:
        if key is None:
            lines.append(f"- [ ] {text} *(human)*")
        else:
            ok = flags[key]
            lines.append(f"- [{'x' if ok else ' '}] {text} *({'automatic: passed' if ok else 'automatic: FAILED'})*")
    lines.append("")
    if problems or warnings:
        lines += ["## Open points", ""] + [f"- **blocking:** {p}" for p in problems] + [f"- {w}" for w in warnings] + [""]
    lines += ["## Claim map (what each scene says, and where it comes from)", "", "| time | narration | claims |", "|---|---|---|"]
    flat = scenes(script)
    for sc, ps in zip(flat, props["scenes"]):
        refs = "; ".join(f"{c} ({led['sources'][claims[c]['source']]['short']}, {claims[c]['locator']})"
                         for c in sc.get("claims", []))
        text = plain(sc.get("narration", "")).replace("|", "/")
        lines.append(f"| {_ts(ps['start'])} | {text[:110] + ('…' if len(text) > 110 else '')} | "
                     f"{refs or ('*' + sc.get('no_claim', 'silent') + '*')} |")
    lines += ["", "## Corrections this episode makes to the popular retelling", ""]
    for c in led.get("corrections", []):
        lines.append(f"- *{c['retelling']}* → {c['what_the_papers_say']} ({', '.join(c['claims'])})")
    lines += ["", "## Rights report", "", "| asset | kind | licence | status | evidence |", "|---|---|---|---|---|"]
    for r in rights:
        lines.append(f"| {r['id']} | {r['kind']} | {r['license']} | {r['status']} | {r.get('evidence', '')} |")
    lines += ["", "Fonts: Space Grotesk, Inter (SIL OFL 1.1, `video/public/fonts`). Voice: Kokoro (Apache 2.0)."]
    return "\n".join(lines) + "\n"


def manifest(script: dict, props: dict, rights: list[dict]) -> list[dict]:
    """The guide's minimum scene record, one per shot, as rendered."""
    status = {r["id"]: r["status"] for r in rights}
    out = []
    for i, (sc, ps) in enumerate(zip(scenes(script), props["scenes"])):
        for k, sh in enumerate(ps["shots"]):
            assets = [sh["asset"]] if sh.get("asset") else []
            out.append({"scene_id": f"s{i:02d}.{k}", "start_ms": int(sh["start"] * 1000), "end_ms": int(sh["end"] * 1000),
                        "narration": plain(sc.get("narration", "")) if k == 0 else "", "claim_ids": sc.get("claims", []),
                        "visual_purpose": sh["type"], "asset_ids": assets, "generation_prompt": None,
                        "disclosure_label": sh.get("label"), "source_chip": sh.get("source"),
                        "crop": None, "animation": "code (video/src/hx)", "transition": "dip 0.4 s",
                        "caption_cues": sum(1 for c in props["captions"] if sh["start"] <= c["start"] < sh["end"]),
                        "music_id": MUSIC_ASSET, "rights_status": {a: status.get(a, "missing") for a in assets} or "no external asset"})
    return out


# ------------------------------------------------------------------ the whole run

def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()[:16]


def make(slug: str, script_name: str, *, refresh: bool = False, skip_voice: bool = False, dry: bool = False) -> Path:
    problems, warnings = check(slug, script_name, refresh=refresh)
    if problems:
        raise SystemExit("Not rendering, fix these first:\n  " + "\n  ".join(problems))
    script, led = load(slug, script_name)
    vertical = script.get("format") == "short"
    name = Path(script_name).stem
    job_id = f"{slug}-{name}"
    job = OUT / job_id
    job.mkdir(parents=True, exist_ok=True)
    if skip_voice and (job / "timings.json").exists():
        timings = read_json(job / "timings.json")
    else:
        timings = voice(job, script)
        write_json(job / "timings.json", timings)
    last = scenes(script)[-1]
    end_extra = float(last.get("seconds", 0)) if not last.get("narration") else 0.0
    tl = timeline(script, timings, end_extra)
    duration = timings["duration"] + end_extra
    warnings += timings.get("names", [])
    write_json(job / "timeline.json", {"inputs": {"script": _sha(episode_dir(slug) / script_name),
                                                  "ledger": _sha(episode_dir(slug) / "ledger.json"),
                                                  "voice": _sha(job / "voice.wav")}, "scenes": tl})
    props = build_props(script, led, timings, tl, job_id, vertical=vertical, end_extra=end_extra)
    from .tts import write_srt
    write_srt(timings["words"], job / "captions.srt")
    from . import originality
    q = quality(script, props, vertical=vertical)
    if "originality" not in script.get("qa_ok", {}):
        q += originality.check(slug, script_name, script, vertical=vertical)
    write_json(job / "props.json", props)
    if dry:
        print("\n".join(q) or "quality gate: nothing to fix")
        print(f"duration {duration:.1f} s; props in {job / 'props.json'}")
        return job / "props.json"
    q, marks = flags(q)
    warnings += marks
    problems += q
    (job / "review.json").unlink(missing_ok=True)  # studio rule 1: a re-render needs a fresh review
    _, music_sha = mix(job, script, tl, duration, vertical=vertical, props=props)
    comp, size = ("HXShort", (1080, 1920)) if vertical else ("HXLong", (1920, 1080))
    final = job / f"{slug}-{name}.mp4"
    render(job, props, job_id, comp).replace(final)
    problems += qc(final, job, size, every=2.0 if vertical else 5.0)
    desc = describe(script, led, props, short=vertical)
    (job / "description.txt").write_text(desc, encoding="utf-8")
    reg = archive.registry()["assets"]
    rights = []
    for aid in used_assets(script):
        a = dict(reg[aid], id=aid)
        if aid == MUSIC_ASSET:
            a["evidence"] = f"generated by studio/music.py, seed {script.get('music_seed', 7)}, sha256 {music_sha[:16]}…"
        else:
            a["evidence"] = a.get("source_page", "")
        rights.append(a)
    write_json(job / "rights.json", rights)
    write_json(job / "scenes.json", manifest(script, props, rights))
    write_json(job / "metadata.json", {"title": script["youtube_title"], "tags": script.get("tags", []),
                                       "description_file": "description.txt", "privacy": "private", "disclosure": disclosure(script),
                                       "made_for_kids": False, "synthetic_media": True, "duration": round(duration, 2)})
    (job / "REVIEW.md").write_text(review_md(script, led, props, problems, warnings, desc, final, rights,
                                             vertical=vertical), encoding="utf-8")
    return final
