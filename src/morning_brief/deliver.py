"""Get the brief to him: Discord text version, an HTML page, and the projector."""

from __future__ import annotations

import html
import shutil
import subprocess
import tempfile
import time
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from .speech import readable

Log = Callable[[str], None]
TZ = ZoneInfo("Europe/Belgrade")
LIMIT = 1900


def _source_urls(shot: dict, news_by_id: dict) -> list[str]:
    out = []
    for s in shot.get("sources") or []:
        if s in news_by_id:
            out.append(news_by_id[s]["url"])
        elif isinstance(s, str) and s.startswith("http"):
            out.append(s)
    return out


def text_version(script: dict, news_by_id: dict, header: str) -> list[str]:
    """Discord messages, each under the 2000-char limit, split on segment boundaries."""
    blocks = [header]
    for seg in script["segments"]:
        lines = [f"**{seg['title']}**"]
        urls: list[str] = []
        for sh in seg["shots"]:
            v = sh.get("visual") or {}
            shows = f" _(shows {Path(v['path']).name})_" if v.get("type") == "file" and v.get("path") else ""
            lines.append(f"- {readable(sh)}{shows}")
            for u in _source_urls(sh, news_by_id):
                if u not in urls:
                    urls.append(u)
        if urls:
            # <url> suppresses Discord's embeds, which would otherwise bury the text.
            lines.append("Sources: " + " ".join(f"<{u}>" for u in urls))
        blocks.append("\n".join(lines))
    msgs, cur = [], ""
    for b in blocks:
        while len(b) > LIMIT:
            cut = b.rfind("\n", 0, LIMIT)
            cut = cut if cut > 0 else LIMIT
            if cur:
                msgs.append(cur)
                cur = ""
            msgs.append(b[:cut])
            b = b[cut:].lstrip("\n")
        if len(cur) + len(b) + 2 > LIMIT:
            msgs.append(cur)
            cur = b
        else:
            cur = f"{cur}\n\n{b}" if cur else b
    if cur:
        msgs.append(cur)
    return msgs


def post_discord(msgs: list[str], log: Log) -> bool:
    exe = shutil.which("hotline-say") or str(Path.home() / ".claude/bin/hotline-say")
    ok = True
    for m in msgs:
        # Message text goes through a file, never a shell string (backticks execute).
        with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False) as f:
            f.write(m)
        r = subprocess.run([exe, "--agent", "morning-brief", "--file", f.name],
                           capture_output=True, text=True)
        Path(f.name).unlink(missing_ok=True)
        if r.returncode != 0:
            ok = False
            log(f"discord: post failed: {r.stderr.strip()[:200]}")
        time.sleep(0.6)
    log(f"discord: posted {len(msgs)} messages" if ok else "discord: some posts failed")
    return ok


def html_page(script: dict, news_by_id: dict, video_name: str, title: str) -> str:
    parts = [f"<!doctype html><html><head><meta charset='utf-8'><title>{html.escape(title)}</title>"
             "<style>body{font-family:system-ui,sans-serif;background:#0b1020;color:#f2f4f8;"
             "max-width:1000px;margin:auto;padding:24px}a{color:#4ea1ff}video{width:100%}"
             "h2{color:#d7263d;text-transform:uppercase;letter-spacing:2px}"
             "small{color:#8a93a8}</style></head><body>",
             f"<h1>{html.escape(title)}</h1><video controls src='{html.escape(video_name)}'></video>"]
    for seg in script["segments"]:
        parts.append(f"<h2>{html.escape(seg['title'])}</h2>")
        for sh in seg["shots"]:
            links = " ".join(f"<a href='{html.escape(u)}'>[source]</a>"
                             for u in _source_urls(sh, news_by_id))
            parts.append(f"<p>{html.escape(readable(sh))} <small>{links}</small></p>")
    parts.append("</body></html>")
    return "".join(parts)


def _show(args: list[str]) -> subprocess.CompletedProcess:
    exe = shutil.which("show") or str(Path.home() / ".local/bin/show")
    cmd = [exe, *args]
    # `show video` leaves a runner behind that serves the file to the projector. Started from a
    # systemd unit (a wake task, a systemd-run job), that runner sits in the unit's cgroup and is
    # killed when the unit ends: on 2026-12-05 auto-play reached the wall and stopped at 0:00.
    # Its own scope lets it outlive whoever asked.
    if args[:1] == ["video"] and shutil.which("systemd-run"):
        import os

        env = {**os.environ}
        env.setdefault("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")
        r = subprocess.run(["systemd-run", "--user", "--scope", "--collect", "-q", *cmd],
                           capture_output=True, text=True, timeout=180, env=env)
        if r.returncode == 0 or not r.stderr.startswith("Failed to"):
            return r
        # systemd-run itself failed (no user bus): play anyway, without the scope.
    return subprocess.run(cmd, capture_output=True, text=True, timeout=180)


def was_played(day: Path) -> bool:
    return (day / "played.json").exists()


def _mark_played(video: Path, how: str) -> None:
    import json

    (video.parent / "played.json").write_text(json.dumps(
        {"at": datetime.now(TZ).isoformat(timespec="seconds"), "video": video.name, "how": how}))


def wall_busy() -> bool:
    """True when the projector is showing something live, so auto-play must not cut in."""
    import json

    try:
        st = json.loads(_show(["status", "--json"]).stdout or "{}")
    except (ValueError, subprocess.SubprocessError):
        return False
    return bool(st.get("alive")) and st.get("phase") not in ("stopped", "error", "failed")


def play(video: Path, deadline: str | None, log: Log, interval: int = 120, how: str = "manual") -> bool:
    """Put the video on the projector; if it is off, retry until `deadline` (HH:MM local).
    Every successful play leaves played.json in the day dir; auto-play reads it."""
    end = None
    if deadline:
        hh, mm = map(int, deadline.split(":"))
        end = datetime.now(TZ).replace(hour=hh, minute=mm, second=0, microsecond=0)
    while True:
        if how == "auto" and was_played(video.parent):
            log("projector: already played today, auto-play stands down")
            return True
        if how == "auto" and wall_busy():
            log("projector: busy with something else, not cutting in")
        else:
            r = _show(["video", str(video)])
            if r.returncode == 0:
                _mark_played(video, how)
                log("projector: playing")
                return True
            log(f"projector: not available ({r.stderr.strip()[:160]})")
        if end is None or datetime.now(TZ) >= end:
            return False
        time.sleep(interval)
