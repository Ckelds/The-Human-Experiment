"""Original music made in code: a calm, curious bed for narration (no third-party tracks, so no Content ID risk).

Slow minor-key pads (detuned saw voices through a soft low-pass), a quiet plucked arpeggio and a soft pulse. The same
seed and length always give the same file, which the rights register records by SHA-256 (licence: original).
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import soundfile as sf

SR = 48000
BPM = 84
# A minor: Am - F - C - G, then Am - F - Dm - E (two-bar chords), as MIDI notes
PROGRESSION = [[57, 60, 64], [53, 57, 60], [48, 55, 60], [55, 59, 62], [57, 60, 64], [53, 57, 60], [50, 53, 57], [52, 56, 59]]


def _hz(m: float) -> float:
    return 440.0 * 2 ** ((m - 69) / 12)


def _lowpass(x: np.ndarray, cutoff: float) -> np.ndarray:
    """A gentle low-pass in the frequency domain (one FFT of the whole bed; fast and deterministic)."""
    spec = np.fft.rfft(x)
    f = np.fft.rfftfreq(len(x), 1 / SR)
    spec *= 1 / np.sqrt(1 + (f / cutoff) ** 4)
    return np.fft.irfft(spec, n=len(x))


def _saw(f: float, n: int, phase: float) -> np.ndarray:
    t = np.arange(n) / SR
    return 2 * ((f * t + phase) % 1.0) - 1


def bed(seconds: float, out: Path, seed: int = 7, pulse: bool = True) -> Path:
    rng = np.random.default_rng(seed)
    n = int(seconds * SR)
    beat = 60 / BPM
    bar = 4 * beat
    chord_len = 2 * bar
    pad = np.zeros(n, dtype=np.float64)
    k = 0
    pos = 0
    while pos < n:
        notes = PROGRESSION[k % len(PROGRESSION)]
        m = min(n - pos, int(chord_len * SR) + int(1.5 * SR))
        seg = np.zeros(m)
        for note in notes + [notes[0] - 12]:
            for det in (-0.07, 0.0, 0.07):
                seg += _saw(_hz(note + det), m, rng.random()) * (0.5 if note < notes[0] else 0.33)
        env = np.ones(m)
        att, rel = min(int(1.2 * SR), m // 2), min(int(1.5 * SR), m // 2)
        env[:att] = np.linspace(0, 1, att)
        env[-rel:] = np.linspace(1, 0, rel)
        pad[pos:pos + m] += seg * env
        pos += int(chord_len * SR)
        k += 1
    pad = _lowpass(pad / 6.0, 900.0)
    # plucked arpeggio: chord tones an octave up, eighth notes, soft and decaying
    pluck = np.zeros(n)
    step = beat / 2
    i = 0
    while True:
        t0 = i * step
        s0 = int(t0 * SR)
        if s0 >= n:
            break
        notes = PROGRESSION[int(t0 // chord_len) % len(PROGRESSION)]
        if rng.random() < 0.72:
            note = notes[[0, 1, 2, 1, 2, 0, 1, 2][i % 8]] + 12
            m = min(n - s0, int(1.4 * SR))
            t = np.arange(m) / SR
            tone = np.sin(2 * np.pi * _hz(note) * t) + 0.25 * np.sin(4 * np.pi * _hz(note) * t)
            pluck[s0:s0 + m] += tone * np.exp(-t * 4.2) * (0.55 + 0.25 * rng.random())
        i += 1
    mix = 0.75 * pad + 0.16 * pluck
    if pulse:  # a soft low pulse on beats 1 and 3
        j = 0
        while True:
            s0 = int(j * 2 * beat * SR)
            if s0 >= n:
                break
            m = min(n - s0, int(0.5 * SR))
            t = np.arange(m) / SR
            mix[s0:s0 + m] += 0.35 * np.sin(2 * np.pi * 55 * t) * np.exp(-t * 9)
            j += 1
    mix /= max(1e-6, np.max(np.abs(mix))) / 0.8
    stereo = np.stack([mix, np.roll(mix, int(0.011 * SR))], axis=1).astype(np.float32)
    out.parent.mkdir(parents=True, exist_ok=True)
    sf.write(out, stereo, SR)
    return out
