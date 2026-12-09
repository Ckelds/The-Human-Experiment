"""One combined post-render review per video (owner rule, all channels): story, visuals and sound/metadata, judged on
the rendered video's contact sheets plus what Whisper heard, the narration, title, description and tags.

    python -m studio review <slug> --script short.json                 Claude reviews (CLI on the subscription, or API)
    python -m studio review <slug> --script short.json --findings f.json   record a review made in the Claude session

Findings go into out/<job>/review.json and a "Combined review" section of REVIEW.md. Every high finding is listed as
blocking until it is fixed and the video re-rendered (upload refuses while REVIEW.md has a blocking line or no review).
Studio rule 1: a review that crashes counts as failed (no review.json is written), and every re-render deletes the
old review, so a rewrite is always reviewed again.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from . import hx
from .config import read_json, write_json

REVIEW_SYSTEM = """You review a finished "The Human Experiment" video before the owner sees it: evidence-led psychology
videos (Shorts 120-150 s in 9:16, documentaries 8-12 min in 16:9) drawn in code in a dark navy, teal and violet look.
You get contact sheets (frames at fixed intervals, labelled with their time), the narration with each scene's start
time, what the voice actually said (Whisper), and the title, description and tags. Claims were checked against the
papers elsewhere: do not fact-check them, but do flag wording that overstates them. Report what a demanding viewer
and editor would notice:
- story: the opening does not ask the video's question, the end does not answer it, a list instead of a story, a
  flat or confusing stretch, advice or diagnosis instead of findings, certainty the evidence does not support;
- visuals: a frame that does not show what the voice says, text cut off, overlapping or too small, an empty or
  cluttered frame, the same picture several times in a row, a diagram that could read as real study footage;
- sound and metadata: a word or name the voice said wrongly (compare script and Whisper), a title or description
  the video does not pay off, clickbait, tags that do not fit.
high = the owner would not publish it like this; medium = worth fixing; low = a note. Never invent a problem."""

REVIEW_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["findings"],
    "properties": {"findings": {"type": "array", "items": {
        "type": "object", "additionalProperties": False,
        "required": ["area", "severity", "time", "problem", "fix"],
        "properties": {"area": {"type": "string", "enum": ["story", "visuals", "sound", "metadata"]},
                       "severity": {"type": "string", "enum": ["high", "medium", "low"]},
                       "time": {"type": "string", "description": "m:ss in the video, or '-' for metadata"},
                       "problem": {"type": "string"}, "fix": {"type": "string"},
                       "status": {"type": "string"}}}}},
}


def _prompt(job: Path, script: dict) -> str:
    props, timings = read_json(job / "props.json"), read_json(job / "timings.json")
    meta = read_json(job / "metadata.json")
    lines = []
    for sc, ps in zip(hx.scenes(script), props["scenes"]):
        if sc.get("narration"):
            lines.append(f"{hx._ts(ps['start'])} {hx.plain(sc['narration'])}")
    heard = [f"{hx._ts(s['start'])} {s.get('heard', '')}" for s in timings["segments"]]
    led = hx.load(job.name.rsplit("-", 1)[0], f"{job.name.rsplit('-', 1)[1]}.json")[1]
    sources = "\n".join(f"- {s['citation']} https://doi.org/{s['doi']}" for s in led["sources"].values())
    return (f"SOURCES (all of them, from the research ledger):\n{sources}\n\nANGLE: {script.get('angle', '')}\nTITLE: {meta['title']}\nTAGS: {', '.join(meta.get('tags', []))}\n"
            f"DESCRIPTION:\n{(job / 'description.txt').read_text()}\n\nNARRATION:\n" + "\n".join(lines) +
            "\n\nWHAT THE VOICE SAID (Whisper):\n" + "\n".join(heard))


def run(slug: str, script_name: str, findings_file: str | None = None) -> list[dict]:
    script, _ = hx.load(slug, script_name)
    job = hx.OUT / f"{slug}-{Path(script_name).stem}"
    sheets = sorted(job.glob("contact-*.jpg"))
    if findings_file:
        findings = read_json(Path(findings_file))["findings"]
        by = "Claude session (contact sheets, Whisper transcript, metadata)"
    else:
        from . import llm
        findings = llm.structured(system=REVIEW_SYSTEM, prompt=_prompt(job, script), schema=REVIEW_SCHEMA,
                                  model="claude-opus-5-5", effort="high", images=sheets)["findings"]
        by = "Claude (llm.structured, contact sheets)"
    write_json(job / "review.json", {"by": by, "sheets": [p.name for p in sheets], "findings": findings})
    _into_review_md(job, findings, by)
    return findings


def _into_review_md(job: Path, findings: list[dict], by: str) -> None:
    path = job / "REVIEW.md"
    text = re.sub(r"\n## Combined review.*?(?=\n## |\Z)", "", path.read_text(), flags=re.S)
    rows = [f"\n## Combined review (story, visuals, sound/metadata)\n\nReviewed by: {by}\n",
            "| severity | area | time | problem | fix | status |", "|---|---|---|---|---|---|"]
    for f in sorted(findings, key=lambda f: ["high", "medium", "low"].index(f["severity"])):
        rows.append(f"| {f['severity']} | {f['area']} | {f['time']} | {f['problem']} | {f['fix']} | "
                    f"{f.get('status', 'open')} |")
    open_high = [f for f in findings if f["severity"] == "high" and f.get("status") != "fixed"]
    rows += [""] + [f"- **blocking:** review finding not fixed: {f['problem']}" for f in open_high]
    path.write_text(text.rstrip() + "\n" + "\n".join(rows) + "\n", encoding="utf-8")
