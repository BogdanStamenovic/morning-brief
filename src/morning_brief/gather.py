"""Collect the raw facts for one brief. Everything here is read-only.

Each gatherer returns plain JSON-able data and never raises for a single bad
source: a dead feed or channel becomes an entry in `errors`, so one outage
degrades the brief instead of killing it.
"""

from __future__ import annotations

import calendar
import json
import re
import sqlite3
import subprocess
import time
import urllib.request
from collections.abc import Callable
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from html import unescape
from pathlib import Path

import feedparser

from .config import FEEDS, MARKETS, SECTION_WINDOW_DAYS, USER_AGENT, Settings, read_env_file

Log = Callable[[str], None]
DISCORD_EPOCH_MS = 1420070400000


def http_get(url: str, headers: dict[str, str] | None = None, timeout: float = 20) -> bytes:
    h = {"User-Agent": USER_AGENT}
    h.update(headers or {})
    req = urllib.request.Request(url, headers=h)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def strip_html(s: str) -> str:
    s = re.sub(r"<(script|style).*?</\1>", " ", s or "", flags=re.DOTALL)
    return re.sub(r"\s+", " ", unescape(re.sub(r"<[^>]+>", " ", s))).strip()


# ---------------------------------------------------------------- agents

def _snowflake(ts: float) -> int:
    return (int(ts * 1000) - DISCORD_EPOCH_MS) << 22


MAX_PAGES = 10
HANDOFF_CHARS = 3000


def _handoff_tail(path: str | None) -> str:
    """The end of an agent's handoff note: agents append, so the tail is the current state."""
    if not path:
        return ""
    try:
        text = Path(path).read_text(errors="replace")
    except OSError:
        return ""
    return text[-HANDOFF_CHARS:]


def gather_agents(cfg: Settings, since: float, log: Log) -> dict:
    env = read_env_file(cfg["hotline_env"])
    token = env.get("HOTLINE_BOT_TOKEN")
    errors: list[str] = []
    try:
        raw = json.loads(Path(cfg["agents_json"]).read_text())
        agents = list(raw.values())[0] if isinstance(raw, dict) else raw
    except (OSError, ValueError) as e:
        return {"agents": [], "errors": [f"agents.json: {e}"]}
    # hotline's user id posts as Bogdan; the bot posts on behalf of agents.
    owner_id = env.get("DISCORD_USER_ID", "")
    out = []
    after = _snowflake(since)
    for a in agents:
        ch = a.get("channel_id")
        if not ch or not token:
            continue
        # Paged: one read of 60 cut 3 of 5 busy channels on 2026-12-07. With `after`, Discord
        # returns the batch right after the cursor, so page forward until a short batch.
        msgs: list[dict] = []
        cursor = after
        try:
            for _ in range(MAX_PAGES):
                body = http_get(
                    f"https://discord.com/api/v10/channels/{ch}/messages?limit=100&after={cursor}",
                    {
                        "Authorization": f"Bot {token}",
                        # Discord 403s reads without a DiscordBot UA (hotline CLAUDE.md §13).
                        "User-Agent": "DiscordBot (https://github.com/BogdanStamenovic/morning-brief, 0.1)",
                    },
                )
                page = json.loads(body)
                time.sleep(0.25)
                msgs += page
                if len(page) < 100:
                    break
                cursor = max(int(m["id"]) for m in page)
        except Exception as e:  # noqa: BLE001 - one channel must not stop the run
            errors.append(f"{a['name']}: {e}")
            if not msgs:
                continue
        if not msgs:
            continue
        msgs.sort(key=lambda m: m["timestamp"])
        posts = []
        for m in msgs:
            text = m.get("content", "").strip()
            if not text:
                continue
            who = "Bogdan" if m["author"]["id"] == owner_id else "agent"
            posts.append({"at": m["timestamp"][:16], "who": who, "text": text})
        if not posts:
            continue
        out.append(
            {
                "name": a["name"],
                "task": a.get("task", ""),
                "parent": a.get("parent"),
                "posts": posts,
                "n_posts": len(posts),
                "handoff": _handoff_tail(a.get("handoff")),
            }
        )
    out.sort(key=lambda x: -x["n_posts"])
    log(f"agents: {len(out)} active channels in window")
    return {"agents": out, "errors": errors}


def gather_git(cfg: Settings, since: float, log: Log) -> list[dict]:
    root = Path(cfg["repos_root"])
    iso = datetime.fromtimestamp(since, UTC).isoformat()
    res = []
    for d in sorted(root.iterdir()):
        if not (d / ".git").exists():
            continue
        try:
            r = subprocess.run(
                ["git", "-C", str(d), "log", "--all", f"--since={iso}", "--format=%s"],
                capture_output=True, text=True, timeout=20,
            )
        except (OSError, subprocess.TimeoutExpired):
            continue
        subjects = [s for s in r.stdout.splitlines() if s.strip()]
        if subjects:
            res.append({"repo": d.name, "commits": len(subjects), "subjects": subjects[:8]})
    res.sort(key=lambda x: -x["commits"])
    log(f"git: {len(res)} repos with commits, {sum(x['commits'] for x in res)} commits")
    return res


# ---------------------------------------------------------------- track

def gather_track(cfg: Settings, log: Log) -> dict:
    db = Path(cfg["track_db"])
    if not db.exists():
        return {"assignments": [], "listings": [], "errors": ["track db missing"]}
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    try:
        assigns = [dict(r) for r in con.execute(
            "select id, text, status, market, last_run_at, runs_count from assignments"
            " where status='active'")]
        live = [dict(r) for r in con.execute(
            "select id, assignment_id, source, title, price, currency, url, score, page_state,"
            " page_note, condition, first_seen_at, last_seen_at, rationale from listings_current"
            " where retired_at is null order by (page_state='in_stock') desc, score desc limit 12")]
        retired = [dict(r) for r in con.execute(
            "select title, price, currency, retired_reason, retired_note, retired_at"
            " from listings_current where retired_at is not null order by retired_at desc limit 8")]
        states = {r[0] or "none": r[1] for r in con.execute(
            "select page_state, count(*) from listings_current where retired_at is null group by 1")}
    finally:
        con.close()
    log(f"track: {len(assigns)} assignments, {len(live)} live listings, states {states}")
    return {"assignments": assigns, "listings": live, "retired": retired, "states": states}


# ---------------------------------------------------------------- news

def gather_news(since: float, log: Log, per_feed: int = 12) -> dict:
    items: list[dict] = []
    errors: list[str] = []
    base_since = since
    for section, feeds in FEEDS.items():
        days = SECTION_WINDOW_DAYS.get(section)
        since = min(base_since, time.time() - days * 86400) if days else base_since
        for name, url in feeds:
            try:
                parsed = feedparser.parse(http_get(url))
            except Exception as e:  # noqa: BLE001
                errors.append(f"{name}: {e}")
                continue
            n = 0
            for e in parsed.entries:
                ts = None
                for key in ("published_parsed", "updated_parsed"):
                    if e.get(key):
                        ts = calendar.timegm(e[key])
                        break
                if ts is None and e.get("published"):
                    try:
                        ts = parsedate_to_datetime(e["published"]).timestamp()
                    except (TypeError, ValueError):
                        pass
                if ts is not None and ts < since:
                    continue
                link = e.get("link")
                if not link:
                    continue
                img = None
                for m in e.get("media_content", []) + e.get("media_thumbnail", []):
                    if m.get("url"):
                        img = m["url"]
                items.append({
                    "id": f"n{len(items) + 1}",
                    "section": section,
                    "source": name,
                    "title": strip_html(e.get("title", "")),
                    "summary": strip_html(e.get("summary", ""))[:500],
                    "url": link,
                    "published": datetime.fromtimestamp(ts, UTC).isoformat()[:16]
                    if ts else None,
                    "feed_image": img,
                })
                n += 1
                if n >= per_feed:
                    break
    log(f"news: {len(items)} items, {len(errors)} feed errors")
    return {"items": items, "errors": errors}


# ---------------------------------------------------------------- markets

def gather_markets(log: Log) -> dict:
    out = []
    errors = []
    for sym, label in MARKETS:
        url = (f"https://query1.finance.yahoo.com/v8/finance/chart/"
               f"{urllib.request.quote(sym)}?range=1mo&interval=1d")
        try:
            d = json.loads(http_get(url, {"User-Agent": "Mozilla/5.0"}))
            r = d["chart"]["result"][0]
            closes = r["indicators"]["quote"][0]["close"]
            stamps = r["timestamp"]
            pts = [(t, c) for t, c in zip(stamps, closes) if c is not None]
            meta = r["meta"]
            # The daily series ends with the latest session, so the day's move is the
            # last close against the one before it.
            # Yahoo sometimes skips a day for 24/7 assets (BTC had no 12-04 bar on
            # 2026-12-05), so the reference date is recorded and must be quoted.
            last = pts[-1][1]
            prev = pts[-2][1] if len(pts) >= 2 else None
            prev_date = (datetime.fromtimestamp(pts[-2][0], UTC).strftime("%Y-%m-%d")
                         if len(pts) >= 2 else None)
            out.append({
                "symbol": sym, "label": label, "last": last,
                "change_pct": (last - prev) / prev * 100 if prev else None,
                "change_since": prev_date,
                "month_pct": (last - pts[0][1]) / pts[0][1] * 100 if pts else None,
                "currency": meta.get("currency"),
                "as_of": datetime.fromtimestamp(meta.get("regularMarketTime", 0),
                                                UTC).isoformat()[:16],
                "series": [[t, c] for t, c in pts],
                "source_url": f"https://finance.yahoo.com/quote/{urllib.request.quote(sym)}",
            })
        except Exception as e:  # noqa: BLE001
            errors.append(f"{sym}: {e}")
    log(f"markets: {len(out)} series, {len(errors)} errors")
    return {"quotes": out, "errors": errors}


def gather_all(cfg: Settings, since: float, log: Log) -> dict:
    now = time.time()
    agents = gather_agents(cfg, since, log)
    return {
        "generated_at": datetime.fromtimestamp(now, UTC).isoformat(),
        "window_start": datetime.fromtimestamp(since, UTC).isoformat(),
        "agents": agents["agents"],
        "git": gather_git(cfg, since, log),
        "track": gather_track(cfg, log),
        # News is "the last day" whatever the agents window is: a second brief on the
        # same morning must not shrink the world to the hour since the first one.
        "news": gather_news(max(min(since, now - 26 * 3600), now - 30 * 3600), log),
        "markets": gather_markets(log),
        "errors": {"agents": agents["errors"]},
    }
