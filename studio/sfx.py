"""Original sound effects made in code, placed on what happens on screen (studio rule 4: a sound of its own, no
identical whoosh on every cut). A sound plays only on a reveal: a stamp landing, a result appearing, a star, a gauge
settling. Each kind has a small family of variants (pitch and length vary by seed), so repeats never sound identical.
"""
from __future__ import annotations

import numpy as np

SR = 48000


def _env(n: int, attack: float, decay: float) -> np.ndarray:
    t = np.arange(n) / SR
    a = np.clip(t / max(attack, 1e-4), 0, 1)
    return a * np.exp(-t / max(decay, 1e-4))


def _tone(f: float, dur: float, attack=0.004, decay=0.12, harm=0.3) -> np.ndarray:
    n = int(dur * SR)
    t = np.arange(n) / SR
    w = np.sin(2 * np.pi * f * t) + harm * np.sin(4 * np.pi * f * t)
    return w * _env(n, attack, decay)


def sound(kind: str, rng: np.random.Generator) -> np.ndarray:
    k = 2 ** (rng.uniform(-2, 2) / 12)  # up to two semitones either way
    if kind == "stamp":   # a soft, low thump with a little paper snap
        n = int(0.32 * SR)
        thump = _tone(90 * k, 0.32, 0.002, 0.07, 0.6)
        snap = rng.standard_normal(n) * _env(n, 0.001, 0.012) * 0.35
        return thump + snap
    if kind == "result":  # a short two-note marimba-like tick
        return np.concatenate([_tone(660 * k, 0.09, 0.002, 0.05), _tone(880 * k, 0.16, 0.002, 0.07)])
    if kind == "rise":    # a gentle upward sweep for a star or a reveal
        n = int(0.55 * SR)
        t = np.arange(n) / SR
        f = 320 * k * (1 + 1.6 * t / t[-1])
        return np.sin(2 * np.pi * np.cumsum(f) / SR) * _env(n, 0.12, 0.35) * 0.7
    if kind == "settle":  # a low, flat tone: nothing changed
        return _tone(150 * k, 0.5, 0.02, 0.25, 0.15) * 0.8
    if kind == "pop":     # a light bubble pop
        return _tone(520 * k, 0.08, 0.001, 0.03, 0.1) * 0.7
    return np.zeros(1)


def events(props: dict) -> list[tuple[float, str]]:
    """(time, kind) for every reveal in the props, at most one sound per 0.35 s."""
    out = []
    for sc in props["scenes"]:
        for sh in sc["shots"]:
            t0 = sh["start"] if sh["start"] > 0 else -3.0  # a Short's first shot starts 3 s into its own animation
            ty = sh["type"]
            if ty == "pair":
                if any((sh.get(k) or {}).get("stamp") for k in ("left", "right")):
                    out.append((t0 + sh.get("stampAt", 2.5), "stamp"))
                if sh.get("pick") is not None:
                    out.append((t0 + sh.get("pickAt", 1.5), "rise"))
            elif ty == "verdict":
                for r in sh.get("rows", []):
                    if 0.3 < r.get("at", 99) < 60:
                        out.append((t0 + r["at"], "result"))
            elif ty == "gauge":
                out.append((t0 + sh.get("moveAt", 1.2) + 1.2, "settle"))
                if sh.get("stamp"):
                    out.append((t0 + sh.get("stampAt", 3.0), "stamp"))
            elif ty == "meeting":
                if sh.get("star") is not None:
                    out.append((t0 + sh.get("starAt", 99), "rise"))
                for b in sh.get("beats", []):
                    if b.get("kind") in ("first", "claim"):
                        out.append((t0 + b["at"], "pop"))
            elif ty == "scoreboard":
                out.append((t0 + sh.get("revealAt", 2.0), "result"))
                if any(r.get("stamp") for r in sh.get("rows", [])):
                    out.append((t0 + sh.get("stampAt", sh.get("revealAt", 2.0) + 1.4), "stamp"))
            elif ty == "stat":
                out.append((t0 + 1.4, "result"))
    out = sorted((t, k) for t, k in out if t >= 0)
    kept: list[tuple[float, str]] = []
    for t, k in out:
        if not kept or t - kept[-1][0] >= 0.35:
            kept.append((t, k))
    return kept


def track(props: dict, duration: float, seed: int, level_db: float = -14.0) -> np.ndarray:
    rng = np.random.default_rng(seed + 101)
    out = np.zeros(int((duration + 1) * SR), dtype=np.float64)
    gain = 10 ** (level_db / 20)
    for t, kind in events(props):
        snd = sound(kind, rng)
        a = int(t * SR)
        b = min(len(out), a + len(snd))
        if a < len(out):
            out[a:b] += snd[: b - a] * gain
    return out[: int(duration * SR)]
