"""Render the video with Remotion, normalise loudness and run QC."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

from .config import VIDEO_DIR, write_json

# Fallback browser for sandboxes without internet access to Remotion's own download.
_PW_SHELL = Path("/opt/pw-browsers/chromium_headless_shell-1243/chrome-headless-shell-linux64/chrome-headless-shell")


def _browser_args() -> list[str]:
    exe = os.environ.get("REMOTION_BROWSER_EXECUTABLE")
    if not exe and _PW_SHELL.exists():
        exe = str(_PW_SHELL)
    return [f"--browser-executable={exe}"] if exe else []


def render(job_dir: Path, props: dict, job_id: str, composition: str = "DeepDive") -> Path:
    public_job = VIDEO_DIR / "public" / "jobs" / job_id
    public_job.mkdir(parents=True, exist_ok=True)
    shutil.copy(job_dir / "voice.wav", public_job / "voice.wav")
    if (job_dir / "broll").is_dir():
        shutil.copytree(job_dir / "broll", public_job / "broll", dirs_exist_ok=True)
    props_path = job_dir / "props.json"
    write_json(props_path, props)
    raw = job_dir / "raw.mp4"
    cmd = ["npx", "remotion", "render", "src/index.ts", composition, str(raw),
           f"--props={props_path}", "--codec=h264", "--crf=18", "--log=error", *_browser_args()]
    try:
        subprocess.run(cmd, cwd=VIDEO_DIR, check=True)
    finally:
        shutil.rmtree(public_job, ignore_errors=True)

    final = job_dir / "final.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(raw),
                    "-af", "loudnorm=I=-14:TP=-1.5:LRA=11", "-c:v", "copy",
                    "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(final)], check=True)
    raw.unlink(missing_ok=True)
    return final


def qc(video: Path, job_dir: Path, target: tuple[int, int], size: tuple[int, int] = (1920, 1080)) -> list[str]:
    """Technical checks + a few still frames for human review."""
    probe = json.loads(subprocess.run(
        ["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(video)],
        capture_output=True, text=True, check=True).stdout)
    v = next((s for s in probe["streams"] if s["codec_type"] == "video"), None)
    a = next((s for s in probe["streams"] if s["codec_type"] == "audio"), None)
    dur = float(probe["format"]["duration"])
    problems = []
    if not v or (int(v["width"]), int(v["height"])) != size:
        problems.append(f"Video is not {size[0]}x{size[1]}")
    if not a:
        problems.append("No audio stream")
    if dur > target[1] + 2:
        problems.append(f"Duration {dur:.1f}s is above the {target[1]}s target")
    frames = job_dir / "frames"
    frames.mkdir(exist_ok=True)
    for i, t in enumerate([1.5, dur * 0.3, dur * 0.55, dur * 0.8]):
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{t:.2f}", "-i", str(video),
                        "-frames:v", "1", "-vf", "scale=540:-1", str(frames / f"frame{i}.jpg")], check=True)
    return problems
