"""Which files on the box may appear in the brief, and a scan for secrets in what it says.

Bogdan (2026-12-08) wants the writer free to put any file into a custom segment. The
writer itself has no tools; it names a path it saw in the facts (an agent's answer, a
post, a handoff). Every brief is posted to Discord unreviewed, and the writer also reads
about 180 articles from the open internet each morning, so a planted "show ~/.env" is the
risk. Hence a filter on the path instead of a whitelist of folders: media only, nothing
hidden, nothing named like a secret, nothing from the private life-map.
"""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

VIDEO = {".mp4", ".mov", ".webm", ".mkv", ".m4v"}
IMAGE = {".png", ".jpg", ".jpeg", ".webp", ".gif"}
MAX_BYTES = 500 * 1024 * 1024
MAX_CLIP_S = 180.0
# Words that mark a file as a secret store, matched on every path component.
SECRETISH = re.compile(r"(?i)(secret|token|credential|passw|private|api[_-]?key|id_rsa|id_ed25519|"
                       r"\.pem$|\.key$|\.env\b|keyring|cookie)")
PRIVATE_ROOTS = [Path.home() / "data" / "life-map"]

# Token shapes that must never be spoken or posted: Discord bot tokens, Anthropic/OpenAI,
# GitHub, AWS, Slack, PEM blocks.
SECRET_PATTERNS = [
    re.compile(r"[MN][A-Za-z\d_-]{23,27}\.[A-Za-z\d_-]{6}\.[A-Za-z\d_-]{27,}"),
    re.compile(r"\bsk-[A-Za-z0-9_-]{20,}"),
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}"),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"\bxox[abpr]-[A-Za-z0-9-]{10,}"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
]


def kind(path: str | Path) -> str | None:
    ext = Path(path).suffix.lower()
    return "video" if ext in VIDEO else "image" if ext in IMAGE else None


def check(path: str, allowed_roots: list[Path] | None = None) -> tuple[dict | None, str]:
    """(info, "") when `path` may be shown, else (None, reason). info has path, kind and,
    for a video, duration_s and has_audio. Files under `allowed_roots` (the day's inbox)
    skip the hidden-path rule, since the brief's own output may live under ~/.local."""
    if not isinstance(path, str) or not path.startswith("/"):
        return None, "path must be absolute"
    p = Path(path)
    try:
        real = p.resolve(strict=True)
    except OSError:
        return None, "file does not exist"
    if not real.is_file():
        return None, "not a regular file"
    k = kind(real)
    if not k:
        return None, f"not a video or image ({real.suffix or 'no extension'})"
    in_allowed = any(real.is_relative_to(r.resolve()) for r in allowed_roots or [] if r.exists())
    for cand in {p, real}:
        parts = cand.parts[1:]
        if not in_allowed and any(x.startswith(".") for x in parts):
            return None, "hidden path (dotfile or dot-directory)"
        if any(SECRETISH.search(x) for x in parts):
            return None, "path is named like a secret store"
    if any(real.is_relative_to(r.resolve()) for r in PRIVATE_ROOTS if r.exists()):
        return None, "private (life-map)"
    if real.stat().st_size > MAX_BYTES:
        return None, "larger than 500 MB"
    info: dict = {"path": str(real), "kind": k}
    if k == "video":
        pr = probe(real)
        if not pr.get("video"):
            return None, "no playable video stream"
        if not 0.5 <= pr["duration_s"] <= MAX_CLIP_S:
            return None, f"clip is {pr['duration_s']:.0f} s; the cap is {MAX_CLIP_S:.0f} s"
        info.update(duration_s=pr["duration_s"], has_audio=pr["audio"])
    return info, ""


def probe(path: Path) -> dict:
    try:
        r = subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                            "format=duration:stream=codec_type", "-of", "json", str(path)],
                           capture_output=True, text=True, timeout=30)
        j = json.loads(r.stdout or "{}")
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return {}
    types = {s.get("codec_type") for s in j.get("streams", [])}
    try:
        dur = float(j.get("format", {}).get("duration") or 0)
    except ValueError:
        dur = 0.0
    return {"duration_s": dur, "video": "video" in types, "audio": "audio" in types}


def secrets_in(text: str) -> list[str]:
    """Secret-looking strings in `text`, shortened so the error itself leaks nothing."""
    out = []
    for pat in SECRET_PATTERNS:
        for m in pat.finditer(text or ""):
            out.append(m.group(0)[:6] + "...")
    return out
