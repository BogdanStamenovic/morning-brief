"""Anchor voice. Backends: kokoro (default, local ONNX), cvoice (local cloned voice),
espeak (always-present fallback). A clip that comes back silent or empty fails over
to the next backend, so a voice problem costs quality, never the whole brief.
"""

from __future__ import annotations

import subprocess
import tempfile
from collections.abc import Callable
from pathlib import Path

import numpy as np
import soundfile as sf

from .config import Settings

SR = 24000
Log = Callable[[str], None]


def _resample(x: np.ndarray, sr: int) -> np.ndarray:
    if sr == SR:
        return x.astype(np.float32)
    n = int(len(x) * SR / sr)
    return np.interp(np.linspace(0, len(x) - 1, n), np.arange(len(x)), x).astype(np.float32)


def _read(path: Path) -> np.ndarray:
    x, sr = sf.read(str(path), dtype="float32", always_2d=True)
    return _resample(x.mean(axis=1), sr)


class Voice:
    def __init__(self, cfg: Settings, log: Log):
        self.cfg = cfg
        self.log = log
        self._kokoro = None
        order = [cfg["voice_backend"], "kokoro", "espeak"]
        self.order = list(dict.fromkeys(order))
        self.used: dict[str, int] = {}

    def _kokoro_say(self, text: str) -> np.ndarray:
        if self._kokoro is None:
            from kokoro_onnx import Kokoro

            m = self.cfg.models_dir
            self._kokoro = Kokoro(str(m / "kokoro-v1.0.int8.onnx"), str(m / "voices-v1.0.bin"))
        v = self.cfg["kokoro_voice"]
        samples, sr = self._kokoro.create(text, voice=v, speed=float(self.cfg["kokoro_speed"]),
                                          lang="en-gb" if v.startswith("b") else "en-us")
        return _resample(np.asarray(samples), sr)

    def _cvoice_say(self, text: str) -> np.ndarray:
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "o.wav"
            subprocess.run(["cvoice", "say", "-p", self.cfg["cvoice_profile"], text, "-s", str(out),
                            "-d"], check=True, capture_output=True, timeout=600)
            return _read(out)

    def _espeak_say(self, text: str) -> np.ndarray:
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "o.wav"
            subprocess.run(["espeak-ng", "-v", "en-us", "-s", "165", "-w", str(out), text],
                           check=True, capture_output=True, timeout=120)
            return _read(out)

    def say(self, text: str) -> np.ndarray:
        last: Exception | None = None
        for backend in self.order:
            try:
                x = getattr(self, f"_{backend}_say")(text)
            except Exception as e:  # noqa: BLE001 - fall through to the next backend
                last = e
                self.log(f"voice: {backend} failed: {e}")
                continue
            rms = float(np.sqrt(np.mean(x ** 2))) if len(x) else 0.0
            if len(x) < SR * 0.3 or rms < 1e-3:
                self.log(f"voice: {backend} returned silence for {text[:40]!r}, falling back")
                continue
            self.used[backend] = self.used.get(backend, 0) + 1
            peak = float(np.max(np.abs(x)))
            return (x / peak * 0.89).astype(np.float32) if peak > 0 else x
        raise RuntimeError(f"no voice backend produced audio: {last}")
