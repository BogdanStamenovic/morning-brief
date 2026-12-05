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

SR = 48000  # pipeline rate: keeps 44.1 kHz voices (Dia) intact; final AAC is 48 kHz
Log = Callable[[str], None]


def _resample(x: np.ndarray, sr: int) -> np.ndarray:
    if sr == SR:
        return x.astype(np.float32)
    import soxr  # band-limited; linear interpolation smears 44.1 -> 48 kHz

    return soxr.resample(x.astype(np.float32), sr, SR, quality="HQ").astype(np.float32)


def _read(path: Path) -> np.ndarray:
    x, sr = sf.read(str(path), dtype="float32", always_2d=True)
    return _resample(x.mean(axis=1), sr)


class Voice:
    def __init__(self, cfg: Settings, log: Log):
        self.cfg = cfg
        self.log = log
        self._kokoro = None
        order = [cfg["voice_backend"], "kokoro", "espeak"]
        # "anchor" is batch-only (one GPU model load for the whole script); per-line
        # say() never uses it, so it only appears in synth_all.
        self.order = [b for b in dict.fromkeys(order) if b != "anchor"]
        self.used: dict[str, int] = {}

    def _kokoro_say(self, text: str, speaker: str = "anchor") -> np.ndarray:
        if self._kokoro is None:
            from kokoro_onnx import Kokoro

            m = self.cfg.models_dir
            self._kokoro = Kokoro(str(m / "kokoro-v1.0.int8.onnx"), str(m / "voices-v1.0.bin"))
        v = KOKORO_SPEAKERS.get(speaker, self.cfg["kokoro_voice"])
        samples, sr = self._kokoro.create(text, voice=v, speed=float(self.cfg["kokoro_speed"]),
                                          lang="en-gb" if v.startswith("b") else "en-us")
        return _resample(np.asarray(samples), sr)

    def _cvoice_say(self, text: str, speaker: str = "anchor") -> np.ndarray:
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "o.wav"
            subprocess.run(["cvoice", "say", "-p", self.cfg["cvoice_profile"], text, "-s", str(out),
                            "-d"], check=True, capture_output=True, timeout=600)
            return _read(out)

    def _espeak_say(self, text: str, speaker: str = "anchor") -> np.ndarray:
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "o.wav"
            subprocess.run(["espeak-ng", "-v", "en-us", "-s", "165", "-w", str(out), text],
                           check=True, capture_output=True, timeout=120)
            return _read(out)

    def say(self, text: str, speaker: str = "anchor") -> np.ndarray:
        last: Exception | None = None
        for backend in self.order:
            try:
                x = getattr(self, f"_{backend}_say")(text, speaker)
            except Exception as e:  # noqa: BLE001 - fall through to the next backend
                last = e
                self.log(f"voice: {backend} failed: {e}")
                continue
            rms = float(np.sqrt(np.mean(x ** 2))) if len(x) else 0.0
            if len(x) < SR * 0.3 or rms < 1e-3:
                self.log(f"voice: {backend} returned silence for {text[:40]!r}, falling back")
                continue
            self.used[backend] = self.used.get(backend, 0) + 1
            self.last_backend = {backend: 1}
            peak = float(np.max(np.abs(x)))
            return (x / peak * 0.89).astype(np.float32) if peak > 0 else x
        raise RuntimeError(f"no voice backend produced audio: {last}")


# Kokoro stand-ins per speaker, used when anchor-voice is absent or misses a line.
KOKORO_SPEAKERS = {"coanchor": "am_adam", "male": "am_michael", "female": "bf_emma",
                   "guest_male": "bm_george", "guest_female": "af_bella"}


def _spk(item: tuple) -> str:
    return item[2] if len(item) > 2 and item[2] else "anchor"


def _cast(item: tuple) -> dict | None:
    return item[3] if len(item) > 3 and item[3] else None


def _fallback(v: "Voice", text: str, speaker: str, cast: dict | None) -> np.ndarray:
    """Per-line backends cannot do nonverbals or one-pass dialogue: drop the
    nonverbals, and speak each [S1]/[S2] turn in its role's voice with a short gap."""
    from .speech import strip_nonverbals, turns

    tt = turns(text)
    if not tt:
        return v.say(strip_nonverbals(text), speaker)
    gap = np.zeros(int(0.22 * SR), np.float32)
    parts: list[np.ndarray] = []
    for tag, chunk in tt:
        clean = strip_nonverbals(chunk)
        if clean:
            parts += [v.say(clean, (cast or {}).get(tag, "anchor")), gap]
    return np.concatenate(parts[:-1]) if parts else v.say(strip_nonverbals(text), speaker)


def _anchor_batch(cfg: Settings, items: list[tuple[str, str]], workdir: Path, log: Log
                  ) -> dict[str, np.ndarray]:
    """Run the external anchor-voice tool once for all lines. Missing lines are simply
    absent from the result; the caller falls back per line."""
    import json
    import shutil

    exe = shutil.which("anchor-voice") or str(Path.home() / ".local/bin/anchor-voice")
    if not Path(exe).exists():
        log("voice: anchor-voice not installed; using fallback backends")
        return {}
    workdir.mkdir(parents=True, exist_ok=True)
    src = workdir / "shots.json"
    src.write_text(json.dumps([{"id": it[0], "text": it[1], "speaker": _spk(it),
                                "cast": _cast(it)} for it in items], ensure_ascii=False))
    out = workdir / "anchor"
    cmd = [exe, "batch", "--engine", cfg["anchor_engine"], "--voice", cfg["anchor_voice"],
           "--in", str(src), "--out", str(out)]
    log(f"voice: anchor-voice batch, {len(items)} lines ({cfg['anchor_engine']}/{cfg['anchor_voice']})")
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=3600)
    if r.returncode != 0:
        log(f"voice: anchor-voice exit {r.returncode}: {r.stderr.strip()[-300:]}")
    res: dict[str, np.ndarray] = {}
    for it in items:
        i = it[0]
        f = out / f"{i}.wav"
        if f.exists():
            try:
                x = _read(f)
            except Exception:  # noqa: BLE001
                continue
            if len(x) > SR * 0.3 and float(np.sqrt(np.mean(x ** 2))) > 1e-3:
                peak = float(np.max(np.abs(x)))
                res[i] = (x / peak * 0.89).astype(np.float32)
    return res


def synth_all(cfg: Settings, items: list[tuple[str, str]], voice_dir: Path, log: Log
              ) -> dict[str, dict]:
    """Synthesise every (id, text) once into voice_dir/<id>.wav (48 kHz mono) and
    return {id: {"path", "duration_s", "backend"}}. Cached: an existing manifest whose
    texts match is reused."""
    import json

    voice_dir.mkdir(parents=True, exist_ok=True)
    man_path = voice_dir / "manifest.json"
    want = {it[0]: (it[1], _spk(it), _cast(it)) for it in items}
    if man_path.exists():
        man = json.loads(man_path.read_text())
        if all(i in man and man[i].get("text") == t and man[i].get("speaker", "anchor") == sp
               and man[i].get("cast") == c and Path(man[i]["path"]).exists()
               for i, (t, sp, c) in want.items()):
            log(f"voice: reusing {len(man)} cached lines")
            return man
    got: dict[str, tuple[np.ndarray, str]] = {}
    if cfg["voice_backend"] == "anchor":
        for i, x in _anchor_batch(cfg, items, voice_dir / "work", log).items():
            got[i] = (x, "anchor")
    v = Voice(cfg, log)
    for it in items:
        i, t = it[0], it[1]
        if i not in got:
            x = _fallback(v, t, _spk(it), _cast(it))
            got[i] = (x, next(iter(v.last_backend)) if hasattr(v, "last_backend") else "fallback")
    man = {}
    for it in items:
        i, t = it[0], it[1]
        x, backend = got[i]
        p = voice_dir / f"{i}.wav"
        sf.write(str(p), x, SR)
        man[i] = {"path": str(p), "duration_s": round(len(x) / SR, 3), "backend": backend,
                  "text": t, "speaker": _spk(it), "cast": _cast(it)}
    man_path.write_text(json.dumps(man, ensure_ascii=False, indent=1))
    counts: dict[str, int] = {}
    for m in man.values():
        counts[m["backend"]] = counts.get(m["backend"], 0) + 1
    log(f"voice: {len(man)} lines, backends {counts}")
    return man
