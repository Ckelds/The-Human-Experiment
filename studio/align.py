"""Measured word timings: faster-whisper listens to the finished voice and we align its words to the script.

tts.synthesize() estimates where each word falls inside a segment from character weights. That drifts by up to
a second in long sentences with numbers, which shows up as captions and chart moves running ahead of or behind
the voice. Here each segment's audio is transcribed with word timestamps, and the transcript is matched to the
script character by character (letters and digits only, so "$787,704" in the script and "787,704" in the
transcript line up). Script words the recogniser does not produce ("dollars" after a number, "percent") get times
between their measured neighbours. A segment where too little matches keeps its estimated timings.

The script text itself is never changed: Whisper only supplies times.
"""
from __future__ import annotations

import difflib
import re
from pathlib import Path

import numpy as np
import soundfile as sf

from .config import MODELS_DIR
from .tts import _word_weights, speakable

MODEL_DIR = MODELS_DIR / "whisper-base.en"
MIN_MATCHED = 0.6  # share of script words that must be measured for a segment to use Whisper times

_model = None


def _whisper():
    global _model
    if _model is None:
        import os
        from faster_whisper import WhisperModel, download_model
        if not (MODEL_DIR / "model.bin").exists():
            os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
            download_model("base.en", output_dir=str(MODEL_DIR))
        _model = WhisperModel(str(MODEL_DIR), device="cpu", compute_type="int8")
    return _model


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


def _to_16k(audio: np.ndarray, sr: int) -> np.ndarray:
    if audio.ndim > 1:
        audio = audio.mean(axis=1)
    if sr == 16000:
        return audio.astype(np.float32)
    n = int(len(audio) * 16000 / sr)
    return np.interp(np.linspace(0, len(audio) - 1, n), np.arange(len(audio)), audio).astype(np.float32)


def _align_segment(words: list[dict], heard: list[tuple[str, float, float]], offset: float,
                   seg_start: float, seg_end: float) -> tuple[list[dict], float]:
    """Return the segment's words with measured times, and the share of words that were matched."""
    # script characters -> word index
    s_chars, s_owner = [], []
    for wi, w in enumerate(words):
        for ch in _norm(speakable(w["text"], years=False)):
            s_chars.append(ch)
            s_owner.append(wi)
    # transcript characters -> time (spread evenly over each recognised word)
    h_chars, h_time = [], []
    for text, start, end in heard:
        n = _norm(text)
        for k, ch in enumerate(n):
            h_chars.append(ch)
            h_time.append(offset + start + (end - start) * (k + 0.5) / len(n))
    first: dict[int, float] = {}
    last: dict[int, float] = {}
    hits = [0] * len(words)
    sm = difflib.SequenceMatcher(None, "".join(s_chars), "".join(h_chars), autojunk=False)
    for a, b, size in sm.get_matching_blocks():
        if size < 2:  # single-letter coincidences are noise
            continue
        for k in range(size):
            wi, t = s_owner[a + k], h_time[b + k]
            first.setdefault(wi, t)
            last[wi] = t
            hits[wi] += 1
    lengths = [max(len(_norm(speakable(w["text"], years=False))), 1) for w in words]
    measured = [hits[i] / lengths[i] >= 0.5 for i in range(len(words))]
    share = sum(measured) / max(len(words), 1)

    out = [dict(w) for w in words]
    # anchors from measured words; the first measured char marks the start, the last one the end
    for i, w in enumerate(out):
        if measured[i]:
            w["start"], w["end"] = first[i], last[i]
    # fill unmeasured runs between anchors in proportion to the usual word weights
    weights = _word_weights([w["text"] for w in words])
    i = 0
    while i < len(out):
        if measured[i]:
            i += 1
            continue
        j = i
        while j < len(out) and not measured[j]:
            j += 1
        lo = out[i - 1]["end"] if i > 0 else seg_start
        hi = out[j]["start"] if j < len(out) else seg_end
        hi = max(hi, lo)
        total = sum(weights[i:j])
        cursor = lo
        for k in range(i, j):
            d = (hi - lo) * weights[k] / total
            out[k]["start"], out[k]["end"] = cursor, cursor + d
            cursor += d
        i = j
    # keep words in order, inside the segment, and contiguous (a caption stays up until the next word starts)
    prev_end = seg_start
    for k, w in enumerate(out):
        w["start"] = min(max(w["start"], prev_end), seg_end)
        w["end"] = min(max(w["end"], w["start"]), seg_end)
        prev_end = w["start"]
    for k in range(len(out) - 1):
        out[k]["end"] = max(out[k]["end"], min(out[k + 1]["start"], out[k]["end"] + 0.6))
        out[k]["end"] = min(out[k]["end"], out[k + 1]["start"])
    out[-1]["end"] = max(out[-1]["end"], min(seg_end, out[-1]["start"] + 0.2))
    for w in out:
        w["start"], w["end"] = round(w["start"], 3), round(w["end"], 3)
    return out, share


def refine(wav_path: Path, timings: dict) -> dict:
    """Replace estimated word times with measured ones where Whisper agrees with the script."""
    audio, sr = sf.read(str(wav_path), dtype="float32")
    model = _whisper()
    words_out, report = [], []
    for seg in timings["segments"]:
        i = seg["index"]
        seg_words = [w for w in timings["words"] if w["segment"] == i]
        pad = 0.1
        a = max(0.0, seg["start"] - pad)
        chunk = _to_16k(audio[int(a * sr):int((seg["end"] + pad) * sr)], sr)
        parts, _ = model.transcribe(chunk, language="en", word_timestamps=True, beam_size=5,
                                    condition_on_previous_text=False, vad_filter=False)
        heard = [(w.word, w.start, w.end) for p in parts for w in (p.words or [])]
        seg["heard"] = "".join(h[0] for h in heard).strip()
        aligned, share = _align_segment(seg_words, heard, a, seg["start"], seg["end"])
        if share >= MIN_MATCHED:
            words_out += aligned
            report.append(f"{share:.0%}")
        else:
            words_out += seg_words
            report.append(f"{share:.0%} (kept estimate)")
    print(f"  word timings measured with Whisper per segment: {', '.join(report)}")
    return {**timings, "words": words_out, "timing_source": "whisper"}
