"""Command-line interface for morning-brief.

stdout carries only real output (JSON reports, status); progress, warnings and
errors go to stderr. Exit codes: 0 success, 1 a stage failed, 2 usage error.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from . import __version__, brief, config, deliver

TZ = ZoneInfo("Europe/Belgrade")


class _UsageError(Exception):
    pass


class _Parser(argparse.ArgumentParser):
    def error(self, message: str):  # type: ignore[override]
        raise _UsageError(message)


def _build_parser() -> argparse.ArgumentParser:
    p = _Parser(prog="morning-brief", description=__doc__.splitlines()[0])
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    p.add_argument("-v", "--verbose", action="store_true")
    p.add_argument("-q", "--quiet", action="store_true")
    sub = p.add_subparsers(dest="cmd", required=True)

    r = sub.add_parser("run", help="produce today's brief (and post it / play it)")
    r.add_argument("--date", help="YYYY-MM-DD (default today, Europe/Belgrade)")
    r.add_argument("--fresh", action="store_true", help="redo every stage, ignore cached outputs")
    r.add_argument("--since-hours", type=float, help="facts window instead of 'since last brief'")
    r.add_argument("--no-post", action="store_true", help="do not post the text version to Discord")
    r.add_argument("--no-play", action="store_true", help="do not put it on the projector")
    r.add_argument("--dry-run", action="store_true", help="show what would run, change nothing")

    pl = sub.add_parser("play", help="put a brief on the projector")
    pl.add_argument("date", nargs="?", help="YYYY-MM-DD (default: latest)")
    pl.add_argument("--wait-until", help="retry while the projector is off, until HH:MM")
    pl.add_argument("--auto", action="store_true",
                    help="scheduled auto-play: today's brief only, once per day (skips if it was "
                         "already played by anyone), never cuts in on something already on the wall")

    po = sub.add_parser("post", help="(re)post a brief's text version to Discord")
    po.add_argument("date", nargs="?")

    sc = sub.add_parser("schedule", help="create/replace the daily wake tasks (mb-run, mb-play)")
    sc.add_argument("--run-at", default="06:45", help="HH:MM Europe/Belgrade to build (default 06:45: a build takes ~1 h)")
    sc.add_argument("--play-at", default=None,
                    help="HH:MM to auto-play on the projector (default: none; he plays it on request)")
    sc.add_argument("--play-until", default=None,
                    help="stop retrying the projector at HH:MM (default: two hours after --play-at)")
    sc.add_argument("--off", action="store_true", help="cancel both tasks")
    sc.add_argument("--if-missing", action="store_true", help="do nothing if mb-run already exists")
    sc.add_argument("--dry-run", action="store_true")

    sv = sub.add_parser("serve", help="read-only localhost HTTP server for the briefs (Range-capable)")
    sv.add_argument("--port", type=int, default=4470)

    sub.add_parser("status", help="latest brief, its checks, and where things live")
    sub.add_parser("doctor", help="check every dependency the pipeline needs")
    return p


def _latest(cfg: config.Settings, date: str | None) -> Path | None:
    root = cfg.out_root
    if date:
        d = root / date
        return d if d.exists() else None
    days = sorted(d for d in root.glob("????-??-??") if (d / "report.json").exists()) \
        if root.exists() else []
    return days[-1] if days else None


def _main_video(vids: list[Path]) -> Path:
    """The day's main cut, not a kept alternate like -v1.mp4 or -v2-chatterbox.mp4."""
    main = [v for v in vids if v.stem.count("-") == 4]
    return (main or vids)[-1]


def _auto_play(cfg: config.Settings, args, log) -> int:
    """Today's brief only; waits for a late build until --wait-until; one play per day."""
    import time

    today = args.date or datetime.now(TZ).strftime("%Y-%m-%d")
    hh, mm = map(int, (args.wait_until or "23:59").split(":"))
    end = datetime.now(TZ).replace(hour=hh, minute=mm, second=0, microsecond=0)
    while True:
        d = cfg.out_root / today
        vids = sorted(d.glob("morning-brief-*.mp4")) if (d / "report.json").exists() else []
        if vids:
            return 0 if deliver.play(_main_video(vids), args.wait_until, log, how="auto") else 1
        if datetime.now(TZ) >= end:
            log(f"auto-play: no brief for {today} by {args.wait_until}")
            return 1
        log(f"auto-play: brief for {today} not built yet, waiting")
        time.sleep(120)


def _doctor(cfg: config.Settings, log) -> int:
    checks = {
        "ffmpeg": bool(shutil.which("ffmpeg")),
        "chrome": bool(shutil.which("google-chrome-stable")),
        "claude": bool(shutil.which("claude")),
        "espeak-ng": bool(shutil.which("espeak-ng")),
        "show": bool(shutil.which("show") or (Path.home() / ".local/bin/show").exists()),
        "hotline-say": bool(shutil.which("hotline-say")
                            or (Path.home() / ".claude/bin/hotline-say").exists()),
        "kokoro_model": (cfg.models_dir / "kokoro-v1.0.int8.onnx").exists(),
        "kokoro_voices": (cfg.models_dir / "voices-v1.0.bin").exists(),
        "track_db": Path(cfg["track_db"]).exists(),
        "agents_json": Path(cfg["agents_json"]).exists(),
        "hotline_env": Path(cfg["hotline_env"]).exists(),
        "out_root": str(cfg.out_root),
    }
    print(json.dumps(checks, indent=1))
    hard = ["ffmpeg", "chrome", "claude", "kokoro_model", "kokoro_voices"]
    return 0 if all(checks[k] for k in hard) else 1


def _next_at(hhmm: str) -> str:
    from datetime import timedelta

    hh, mm = map(int, hhmm.split(":"))
    now = datetime.now(TZ)
    at = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
    if at <= now:
        at += timedelta(days=1)
    return at.isoformat()


def _schedule(args, log) -> int:
    wake = shutil.which("wake") or str(Path.home() / ".local/bin/wake")
    existing = subprocess.run([wake, "list"], capture_output=True, text=True).stdout
    have = {line.split()[0] for line in existing.splitlines()[1:] if line.strip()}
    if args.if_missing and "mb-run" in have:
        log("schedule: mb-run exists, leaving it")
        return 0
    exe = Path.home() / ".local/bin/morning-brief"
    # wake runs tasks with a bare environment: claude, show, hotline-say need PATH.
    path = "PATH=$HOME/.local/bin:$HOME/.claude/bin:/usr/local/bin:/usr/bin:$PATH"
    log_file = Path.home() / ".local/state/morning-brief.log"
    # wake fires tasks one at a time (wake server.py run_once), so a task that runs for an
    # hour stalls every other wake task on the box: govvpn-watch went silent 06:38-07:45 and
    # 09:59-12:01 on 12-06/07 and the VPN idled out. Detach with setsid and bound the run with
    # timeout ourselves; the outcome is in the log file, not in wake's status.
    def detached(cmd: str, secs: int) -> str:
        return (f"setsid -f sh -c '{path} timeout {secs} {exe} {cmd} >> {log_file} 2>&1' "
                "< /dev/null > /dev/null 2>&1")

    tasks: list = [
        ("mb-run", args.run_at, detached("run --no-play", 5400), 60),
    ]
    if args.play_at or args.off:
        at = args.play_at or "10:00"
        hh, mm = map(int, at.split(":"))
        until = args.play_until or f"{min(hh + 2, 23):02d}:{mm:02d}"
        uh, um = map(int, until.split(":"))
        # The wait window plus an hour for the video itself to play out.
        secs = max(0, (uh * 60 + um) - (hh * 60 + mm)) * 60 + 3600
        tasks.append(("mb-play", at, detached(f"play --auto --wait-until {until}", secs), 60))
    rc = 0
    for tid, at, cmd, timeout in tasks:
        if tid in have and not args.dry_run:
            subprocess.run([wake, "cancel", tid], capture_output=True)
        if args.off:
            log(f"schedule: cancelled {tid}")
            continue
        argv = [wake, "add", "--id", tid, "--at", _next_at(at), "--every", "1d", "--backend", "shell",
                "--on", "archserver", "--timeout", str(timeout), "--task", cmd]
        if args.dry_run:
            print(" ".join(argv))
            continue
        r = subprocess.run(argv, capture_output=True, text=True)
        if r.returncode != 0:
            log(f"schedule: {tid} failed: {r.stderr.strip()}")
            rc = 1
        else:
            log(f"schedule: {tid} daily at {at} Europe/Belgrade")
    return rc


def main(argv: Sequence[str] | None = None) -> int:
    try:
        args = _build_parser().parse_args(argv)
    except _UsageError as e:
        print(f"morning-brief: {e}", file=sys.stderr)
        return 2
    quiet = args.quiet

    def log(msg: str) -> None:
        if not quiet:
            stamp = datetime.now(TZ).strftime("%H:%M:%S")
            print(f"[{stamp}] {msg}", file=sys.stderr, flush=True)

    cfg = config.load()
    try:
        if args.cmd == "run":
            rep = brief.run(cfg, log, date=args.date, fresh=args.fresh, since_hours=args.since_hours,
                            post=not args.no_post, play=not args.no_play, dry_run=args.dry_run)
            print(json.dumps(rep, indent=1, default=str))
            return 0
        if args.cmd == "play":
            if args.auto:
                return _auto_play(cfg, args, log)
            d = _latest(cfg, args.date)
            vids = sorted(d.glob("morning-brief-*.mp4")) if d else []
            if not vids:
                log("no brief found")
                return 1
            return 0 if deliver.play(_main_video(vids), args.wait_until, log) else 1
        if args.cmd == "post":
            d = _latest(cfg, args.date)
            if not d:
                log("no brief found")
                return 1
            scr = json.loads((d / "script.json").read_text())
            facts = json.loads((d / "facts.json").read_text())
            news = {i["id"]: i for i in facts["news"]["items"]}
            msgs = deliver.text_version(scr, news, f"**Morning Brief, {d.name}** (repost)")
            return 0 if deliver.post_discord(msgs, log) else 1
        if args.cmd == "status":
            d = _latest(cfg, None)
            st = brief.load_state(cfg)
            rep = json.loads((d / "report.json").read_text()) if d else None
            print(json.dumps({"out_root": str(cfg.out_root), "state": st, "latest": rep},
                             indent=1, default=str))
            return 0
        if args.cmd == "schedule":
            return _schedule(args, log)
        if args.cmd == "serve":
            from .serve import serve

            log(f"serving {cfg.out_root} on 127.0.0.1:{args.port}")
            serve(cfg.out_root, args.port)
            return 0
        if args.cmd == "doctor":
            return _doctor(cfg, log)
    except (RuntimeError, subprocess.SubprocessError, OSError) as e:
        log(f"error: {e}")
        return 1
    return 2
