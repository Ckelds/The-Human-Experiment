#!/usr/bin/env bash
# One-time setup of a fresh checkout: Python env, Remotion deps, Kokoro voice model.
# The Whisper model (models/whisper-base.en) downloads itself on first use; archive media come from
# `python -m studio fetch <slug>` (assets/media/ is not in git).
set -euo pipefail
cd "$(dirname "$0")/.."

python3 -m venv .venv
. .venv/bin/activate
pip install -q --upgrade pip
pip install -q -r requirements.txt

(cd video && npm ci --no-audit --no-fund)

mkdir -p models
base=https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0
for f in kokoro-v1.0.onnx voices-v1.0.bin; do
  [ -s "models/$f" ] || curl -fL --retry 3 -o "models/$f" "$base/$f"
done

echo "Setup done. Try: .venv/bin/python -m studio check follow-the-crowd --script short.json"
