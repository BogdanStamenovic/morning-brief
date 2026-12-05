"""Procedural news music: an intro sting, a looping bed, and segment stingers.

Synthesised here rather than downloaded, so there is no licence question and the
brief works offline. It is deliberately simple (additive synthesis, no samples);
quality is "serviceable TV bed", not a composer's work.
"""

from __future__ import annotations

import numpy as np

SR = 48000  # pipeline rate: keeps 44.1 kHz voices (Dia) intact; final AAC is 48 kHz
BPM = 96
BEAT = 60 / BPM

# D minor: Dm  Bb  F  C, two bars each (i VI III VII).
CHORDS = [[50, 53, 57], [46, 50, 53], [53, 57, 60], [48, 52, 55]]


def _hz(m: float) -> float:
    return 440.0 * 2 ** ((m - 69) / 12)


def _tone(freq: float, dur: float, harmonics: int = 6, detune: float = 0.0) -> np.ndarray:
    t = np.arange(int(dur * SR)) / SR
    out = np.zeros_like(t)
    for h in range(1, harmonics + 1):
        for d in (-detune, detune) if detune else (0.0,):
            out += np.sin(2 * np.pi * freq * h * (1 + d) * t) / (h ** 1.4)
    return out


def _env(n: int, a: float, r: float) -> np.ndarray:
    e = np.ones(n)
    na, nr = max(1, int(a * SR)), max(1, int(r * SR))
    e[:na] = np.linspace(0, 1, na)
    e[-nr:] *= np.linspace(1, 0, nr)
    return e


def bed(seconds: float, seed: int = 7) -> np.ndarray:
    rng = np.random.default_rng(seed)
    n = int(seconds * SR)
    # Notes ring past their bar (pad tails, the last chord): pad by two chords' worth.
    out = np.zeros(n + int(4 * 4 * BEAT * SR) + SR * 2)
    bar = 4 * BEAT
    t0, ci = 0.0, 0
    while t0 < seconds:
        chord = CHORDS[ci % len(CHORDS)]
        dur = 2 * bar
        start = int(t0 * SR)
        for m in chord:
            p = _tone(_hz(m), dur + 0.6, harmonics=5, detune=0.0025)
            out[start:start + len(p)] += 0.10 * p * _env(len(p), 0.8, 1.0)
        bass = _tone(_hz(chord[0] - 12), dur, harmonics=3)
        out[start:start + len(bass)] += 0.16 * bass * _env(len(bass), 0.05, 0.4)
        # eighth-note arpeggio
        arp = chord + [chord[0] + 12]
        for k in range(int(dur / (BEAT / 2))):
            m = arp[k % len(arp)] + 12
            s = start + int(k * BEAT / 2 * SR)
            note = _tone(_hz(m), 0.35, harmonics=3)
            out[s:s + len(note)] += 0.045 * note * np.exp(-np.arange(len(note)) / SR * 9)
        # soft pulse on 1 and 3
        for k in range(int(dur / (2 * BEAT))):
            s = start + int(k * 2 * BEAT * SR)
            tt = np.arange(int(0.25 * SR)) / SR
            kick = np.sin(2 * np.pi * (55 + 60 * np.exp(-tt * 30)) * tt) * np.exp(-tt * 14)
            out[s:s + len(kick)] += 0.22 * kick
        # quiet hi-hat texture
        for k in range(int(dur / (BEAT / 2))):
            s = start + int(k * BEAT / 2 * SR)
            hat = rng.standard_normal(int(0.04 * SR)) * np.exp(-np.arange(int(0.04 * SR)) / SR * 120)
            out[s:s + len(hat)] += 0.012 * np.diff(hat, prepend=0)
        t0 += dur
        ci += 1
    out = out[:n]
    return (out / (np.max(np.abs(out)) + 1e-9) * 0.8).astype(np.float32)


def sting(seconds: float = 6.0) -> np.ndarray:
    """Intro: a rising swell into a chord hit, then a short tail."""
    n = int(seconds * SR)
    out = np.zeros(n)
    rise = 2.2
    t = np.arange(int(rise * SR)) / SR
    noise = np.random.default_rng(1).standard_normal(len(t))
    sweep = np.convolve(noise, np.ones(8) / 8, mode="same") * (t / rise) ** 3
    out[:len(t)] += 0.25 * sweep
    for m in (50, 57, 62):
        s = _tone(_hz(m), rise, harmonics=4) * (t / rise) ** 2
        out[:len(s)] += 0.12 * s
    hit = int(rise * SR)
    for m in (38, 50, 53, 57, 62, 65):
        tone = _tone(_hz(m), seconds - rise, harmonics=6, detune=0.003)
        out[hit:hit + len(tone)] += 0.13 * tone * np.exp(-np.arange(len(tone)) / SR * 1.1)
    tt = np.arange(int(0.6 * SR)) / SR
    boom = np.sin(2 * np.pi * (40 + 80 * np.exp(-tt * 20)) * tt) * np.exp(-tt * 6)
    out[hit:hit + len(boom)] += 0.6 * boom
    return (out / (np.max(np.abs(out)) + 1e-9) * 0.9).astype(np.float32)


def stinger() -> np.ndarray:
    """Short two-note transition between segments."""
    out = np.zeros(int(1.2 * SR))
    for k, m in enumerate((69, 74)):
        s = int(k * 0.14 * SR)
        n = _tone(_hz(m), 1.0, harmonics=4)
        n = n * np.exp(-np.arange(len(n)) / SR * 4)
        out[s:s + len(n)] += 0.3 * n[: len(out) - s]
    return out.astype(np.float32)


def duck(music: np.ndarray, voice: np.ndarray, low: float = 0.10, high: float = 0.32) -> np.ndarray:
    """Sidechain: music sits at `high` in gaps and drops to `low` under speech."""
    n = min(len(music), len(voice))
    win = int(0.05 * SR)
    a = np.abs(voice[:n])
    env = np.convolve(a, np.ones(win) / win, mode="same")
    active = (env > 0.02).astype(np.float32)
    # smooth attack/release so the bed breathes instead of pumping
    k = int(0.35 * SR)
    active = np.convolve(active, np.ones(k) / k, mode="same")
    gain = high - (high - low) * np.clip(active * 1.5, 0, 1)
    return music[:n] * gain
