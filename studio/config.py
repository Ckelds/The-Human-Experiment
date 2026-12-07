from __future__ import annotations

import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = ROOT / "config" / "channels"
OUT_DIR = Path(os.environ.get("STUDIO_OUT_DIR", ROOT / "out"))
VIDEO_DIR = ROOT / "video"
MODELS_DIR = Path(os.environ.get("STUDIO_MODELS_DIR", ROOT / "models"))
SECRETS_DIR = Path(os.environ.get("STUDIO_SECRETS_DIR", ROOT / "secrets"))
FIXTURES_DIR = ROOT / "fixtures"
HISTORY_DIR = Path(os.environ.get("STUDIO_HISTORY_DIR", ROOT / "history"))


def load_channel(channel_id: str) -> dict:
    path = CONFIG_DIR / f"{channel_id}.json"
    if not path.exists():
        available = ", ".join(p.stem for p in CONFIG_DIR.glob("*.json"))
        raise SystemExit(f"Unknown channel '{channel_id}'. Available: {available}")
    return json.loads(path.read_text())


def write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")


def read_json(path: Path):
    return json.loads(path.read_text())
