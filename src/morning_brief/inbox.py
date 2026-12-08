"""Ask the live agents what belongs in today's brief, and collect what they hand over.

Bogdan (2026-12-08): read the channels of agents that are no longer running, and send
one question to the agents that are, so each decides for itself what to contribute.
Each live agent gets one `hotline --to --no-wait` message at the start of the build
and writes its answer into the day's inbox:

    <day>/inbox/<agent>/note.md      what it wants said (or "nothing")
    <day>/inbox/<agent>/<files>      optional images or a short video

note.md is written last and marks the answer as complete. The build waits until every
asked agent has answered or the deadline passes; a silent agent falls back to its
channel posts. Sleeping agents are not woken: a resume re-reads the whole session
(often ~240k tokens) to say nothing.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import time
from collections.abc import Callable
from pathlib import Path

from . import media

Log = Callable[[str], None]
SELF = "morning-brief"
# His message asking for this design, passed as the warrant so agents can verify who wants it.
WARRANT = "1578607586020696214/1579689645497655307"
NOTE_MAX = 4000

QUESTION = """morning-brief -> {name}: Bogdan's morning brief for {date} is being built now (he asked for every running agent to be asked; his message is the warrant). Answer at your own discretion, in under {mins} minutes:
- What did you finish since yesterday? What does Bogdan need to decide or do today?
- Anything you want IN his brief: text, an image, or a short video (<= {cap} s). You may also point at any file on the box by absolute path.
How to answer: put any files in {dir}/ first, then write {dir}/note.md LAST (plain text, under {nmax} chars; name the files you added and say what each shows). If you have nothing for him, write note.md containing just: nothing
Don't reply in chat; the note is what the brief reads. Don't let this interrupt your own work for more than a few minutes."""


def _hotline() -> str:
    for c in (shutil.which("hotline"), str(Path.home() / ".claude/bin/hotline"),
              str(Path.home() / ".local/bin/hotline")):
        if c and Path(c).exists():
            return c
    return "hotline"


def live_agents() -> list[str]:
    """Names of agent sessions running right now (`hotline --list`), minus this tool."""
    try:
        r = subprocess.run([_hotline(), "--list"], capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return []
    names = []
    for line in r.stdout.splitlines():
        m = re.match(r"^(\S+) \(pid \d+", line.strip())
        if m and not m.group(1).startswith(SELF):
            names.append(m.group(1))
    return names


def ask(day: Path, date: str, names: list[str], wait_min: float, log: Log) -> dict:
    inbox = day / "inbox"
    asked = []
    for name in names:
        d = inbox / name
        d.mkdir(parents=True, exist_ok=True)
        msg = QUESTION.format(name=name, date=date, mins=int(wait_min), cap=int(media.MAX_CLIP_S),
                              dir=d, nmax=NOTE_MAX)
        try:
            r = subprocess.run([_hotline(), "--to", name, "--no-wait", "--warrant", WARRANT, msg],
                               capture_output=True, text=True, timeout=60)
            ok = r.returncode == 0
        except (OSError, subprocess.TimeoutExpired) as e:
            ok, r = False, None
            log(f"interview: {name}: {e}")
        if ok:
            asked.append(name)
        else:
            log(f"interview: could not reach {name}: {(r.stderr if r else '').strip()[-200:]}")
    log(f"interview: asked {len(asked)}/{len(names)} live agents: {', '.join(asked) or '-'}")
    return {"asked": asked, "at": time.time(), "deadline": time.time() + wait_min * 60}


def wait(day: Path, sent: dict, log: Log, poll_s: float = 10) -> None:
    pending = set(sent["asked"])
    while pending and time.time() < sent["deadline"]:
        pending = {n for n in pending if not (day / "inbox" / n / "note.md").exists()}
        if pending:
            time.sleep(poll_s)
    if sent["asked"]:
        log(f"interview: {len(sent['asked']) - len(pending)}/{len(sent['asked'])} answered"
            + (f"; no answer from {', '.join(sorted(pending))}" if pending else ""))


def collect(day: Path, asked: list[str], log: Log) -> list[dict]:
    """The answers as facts. Files named in a note (absolute paths) and files dropped in
    the agent's folder both go through media.check; rejected ones are listed with the
    reason so the writer and the report can say what was left out."""
    inbox = day / "inbox"
    out = []
    for name in asked:
        d = inbox / name
        note_p = d / "note.md"
        if not note_p.exists():
            continue
        note = note_p.read_text(errors="replace").strip()[:NOTE_MAX]
        if note.lower().strip(" .\n") == "nothing":
            out.append({"agent": name, "note": "nothing", "files": [], "rejected": []})
            continue
        cands = [str(p) for p in sorted(d.iterdir()) if p.is_file() and p.name != "note.md"]
        cands += [m for m in re.findall(r"(/[^\s`'\"<>()]+\.[A-Za-z0-9]{2,5})", note)
                  if media.kind(m) and m not in cands]
        files, rejected = [], []
        for c in cands[:8]:
            info, why = media.check(c, [inbox])
            if info:
                files.append(info)
            else:
                rejected.append({"path": c, "why": why})
        out.append({"agent": name, "note": note, "files": files, "rejected": rejected})
        if rejected:
            log(f"interview: {name}: rejected {[(r['path'], r['why']) for r in rejected]}")
    return out
