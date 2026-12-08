"""The end-to-end pipeline: gather -> script -> assets -> frames -> render -> deliver.

Every stage writes its output into the day's directory, and a stage whose output
already exists is reused, so a failed run resumes where it broke (`--fresh` redoes all).
"""

from __future__ import annotations

import json
import shutil
import time
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from . import continuity, deliver, frames, gather, inbox, motion, render, script, show, visuals
from .config import Settings

Log = Callable[[str], None]
TZ = ZoneInfo("Europe/Belgrade")


def day_dir(cfg: Settings, date: str) -> Path:
    return cfg.out_root / date


def load_state(cfg: Settings) -> dict:
    try:
        return json.loads(cfg.state_path.read_text())
    except (OSError, ValueError):
        return {}


def save_state(cfg: Settings, state: dict) -> None:
    cfg.state_path.parent.mkdir(parents=True, exist_ok=True)
    cfg.state_path.write_text(json.dumps(state, indent=1))


def _cached(path: Path, fresh: bool, make: Callable[[], object]) -> object:
    if path.exists() and not fresh:
        return json.loads(path.read_text())
    obj = make()
    visuals.dump(path, obj)
    return obj


def prune(cfg: Settings, log: Log) -> None:
    root = cfg.out_root
    if not root.exists():
        return
    cutoff = (datetime.now(TZ) - timedelta(days=int(cfg["keep_days"]))).strftime("%Y-%m-%d")
    for d in root.iterdir():
        if d.is_dir() and len(d.name) == 10 and d.name < cutoff:
            shutil.rmtree(d, ignore_errors=True)
            log(f"prune: removed {d}")


def run(cfg: Settings, log: Log, date: str | None = None, fresh: bool = False,
        since_hours: float | None = None, post: bool = True, play: bool = True,
        dry_run: bool = False) -> dict:
    t_start = time.time()
    now = datetime.now(TZ)
    date = date or now.strftime("%Y-%m-%d")
    out = day_dir(cfg, date)
    out.mkdir(parents=True, exist_ok=True)
    state = load_state(cfg)
    timings: dict[str, float] = {}

    # Window: since the last brief, capped so a long gap doesn't flood the script.
    max_h = float(cfg["window_hours_max"])
    if since_hours is not None:
        since = time.time() - since_hours * 3600
    else:
        since = max(state.get("last_window_end", 0), time.time() - max_h * 3600)
        # Rebuilding a day (--fresh) covers the same window as that day's first build.
        since = state.get("windows", {}).get(date, since)
    state.setdefault("windows", {}).setdefault(date, since)
    log(f"brief {date}: window since "
        f"{datetime.fromtimestamp(since, TZ).strftime('%Y-%m-%d %H:%M')} -> {out}")
    if dry_run:
        return {"date": date, "out": str(out), "window_start": since, "dry_run": True}
    # A finished day is not rebuilt (or re-posted) by a second scheduled firing.
    if (out / "report.json").exists() and not fresh:
        log(f"brief {date} already built; use --fresh to rebuild")
        return json.loads((out / "report.json").read_text())

    # Ask the running agents first, so they work on their answers while news is gathered.
    inbox_json = out / "inbox.json"
    sent = None
    if cfg.values.get("interviews", True) and (fresh or not inbox_json.exists()):
        sent = inbox.ask(out, date, inbox.live_agents(), float(cfg["interview_wait_min"]), log)

    t = time.time()
    facts = _cached(out / "facts.json", fresh, lambda: gather.gather_all(cfg, since, log))
    timings["gather"] = time.time() - t

    feature_path = cfg.features_dir / f"{date}.json"
    feature = json.loads(feature_path.read_text()) if feature_path.exists() else None
    log(f"feature: {'curated file ' + str(feature_path) if feature else 'none; writer picks the lead'}")
    if feature and feature.get("probes"):
        feature = run_probes(feature, log)

    t = time.time()
    img_dir = out / "img"
    assets = _cached(out / "assets.json", fresh, lambda: {
        "news": visuals.fetch_news_images(facts["news"]["items"], img_dir, log),
        "feature": visuals.fetch_feature_images(feature, img_dir, log),
        "charts": visuals.make_charts(facts["markets"]["quotes"], out / "charts", log),
        "listings": _listing_images(facts, img_dir, log),
    })
    timings["assets"] = time.time() - t

    if sent is not None:
        t = time.time()
        inbox.wait(out, sent, log)
        visuals.dump(inbox_json, {"asked": sent["asked"],
                                  "answers": inbox.collect(out, sent["asked"], log)})
        timings["interviews"] = time.time() - t
    if inbox_json.exists():
        facts["inbox"] = {"dir": str(out / "inbox"), **json.loads(inbox_json.read_text())}

    t = time.time()
    since_y = continuity.summarize(facts, continuity.previous(cfg.out_root, date))
    if since_y:
        log(f"continuity: vs {since_y['previous_date']}: {len(since_y['said_yesterday'])} shots said, "
            f"new market data {since_y['markets_with_new_data']}, "
            f"{len(since_y['new_or_changed_listings'])} new listings")
    plan = None
    if cfg.values.get("rotating_desks", True):
        plan = show.plan(date, facts, since_y, state.get("desks", {}), bool(feature))
        log("running order: " + ", ".join(
            p["id"] + (f" ({p['format']})" if p.get("format") else "") for p in plan))
    scr = _cached(out / "script.json", fresh, lambda: script.write_script(
        facts, feature, set(assets["charts"]), set(assets["news"]), cfg["script_model"], log,
        since=since_y, plan=plan))
    if plan:
        accents = {p["id"]: p.get("accent") for p in plan}
        for seg in scr["segments"]:
            seg.setdefault("accent", accents.get(seg["id"]))
        state["desks"] = show.record(state.get("desks", {}), date, plan)
    timings["script"] = time.time() - t

    news_by_id = {i["id"]: i for i in facts["news"]["items"]}
    ctx = {
        "news_images": assets["news"],
        "feature_images": assets["feature"],
        "charts": assets["charts"],
        "quotes": facts["markets"]["quotes"],
        "listings": {li["id"]: li for li in facts["track"].get("listings", [])},
        "listing_images": {int(k): v for k, v in assets.get("listings", {}).items()},
        "news_by_id": news_by_id,
        "feature": feature or {"images": []},
        "date_line": now.strftime("%A, %B %-d, %Y") if date == now.strftime("%Y-%m-%d")
        else datetime.strptime(date, "%Y-%m-%d").strftime("%A, %B %-d, %Y"),
        "bug_date": datetime.strptime(date, "%Y-%m-%d").strftime("%a %d %b").upper(),
    }

    mp4 = out / f"morning-brief-{date}.mp4"
    stats = None
    if cfg.values.get("renderer", "motion") == "motion":
        # The animated Remotion renderer; any failure degrades to the ffmpeg renderer.
        t = time.time()
        try:
            stats = motion.render(scr, ctx, cfg, out, mp4, log, date)
        except Exception as e:  # noqa: BLE001
            log(f"motion: failed, falling back to the ffmpeg renderer: {str(e)[-800:]}")
        timings["render_motion"] = time.time() - t
    if stats is None:
        t = time.time()
        jobs = frames.build_frames(scr, ctx, out / "frames", log)
        timings["frames"] = time.time() - t

        t = time.time()
        stats = render.render(scr, jobs, ctx, cfg, out / "work", mp4, log)
        stats.setdefault("renderer", "ffmpeg")
        timings["render"] = time.time() - t

    title = f"Morning Brief · {ctx['date_line']}"
    (out / "index.html").write_text(deliver.html_page(scr, news_by_id, mp4.name, title))

    checks = measure(scr, facts, stats, news_by_id)
    report = {"date": date, "video": str(mp4), "page": str(out / "index.html"),
              "stats": stats, "checks": checks, "timings_s": {k: round(v, 1) for k, v in timings.items()},
              "feed_errors": facts["news"]["errors"], "market_errors": facts["markets"]["errors"],
              "agent_errors": facts["errors"]["agents"],
              "interviews": {"asked": len((facts.get("inbox") or {}).get("asked", [])),
                             "answered": len((facts.get("inbox") or {}).get("answers", [])),
                             "files": sum(len(a["files"]) for a in (facts.get("inbox") or {}).get("answers", []))}}
    visuals.dump(out / "report.json", report)
    log(f"checks: {json.dumps(checks)}")

    state["last_window_end"] = time.time()
    state["last_brief"] = {"date": date, "video": str(mp4)}
    save_state(cfg, state)
    shutil.rmtree(out / "work", ignore_errors=True)
    prune(cfg, log)

    if post:
        mins = stats["duration_s"] / 60
        header = (f"**Morning Brief, {ctx['date_line']}** ({mins:.1f} min video ready: `{mp4}`; "
                  f"replay with `morning-brief play`). Text version below; every news line links its source.")
        deliver.post_discord(deliver.text_version(scr, news_by_id, header), log)
    if play:
        report["played"] = deliver.play(mp4, cfg["play_deadline"], log, how="run")
        visuals.dump(out / "report.json", report)
        if post and not report["played"]:
            deliver.post_discord([f"Projector was not reachable until {cfg['play_deadline']}; "
                                  "switch it on and run `morning-brief play` to watch."], log)
    report["total_s"] = round(time.time() - t_start, 1)
    return report


def run_probes(feature: dict, log: Log) -> dict:
    """Live checks named in the feature file ("is the site still down?"). Each becomes a
    timestamped fact sourced to the probed URL, so the brief says what WE saw and when."""
    import re
    import urllib.error
    import urllib.request

    from .config import USER_AGENT

    feature = dict(feature)
    now = datetime.now(TZ).strftime("%H:%M")
    for pr in feature.get("probes", []):
        url, label = pr["url"], pr.get("label", pr["url"])
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=15) as r:
                code, body = r.status, r.read(20000).decode("utf-8", "ignore")
        except urllib.error.HTTPError as e:
            code, body = e.code, e.read(20000).decode("utf-8", "ignore")
        except Exception as e:  # noqa: BLE001
            code, body = None, str(e)
        text = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", body)).strip()[:160]
        state = f"HTTP {code}" if code else "no answer"
        fact = (f"Our own check at {now} this morning: {label} returned {state}"
                + (f", page text: \"{text}\"" if text and code else "") + ".")
        feature.setdefault(pr.get("into", "facts"), []).append({"text": fact, "source": url})
        log(f"probe: {label} -> {state}")
    return feature


def _listing_images(facts: dict, img_dir: Path, log: Log) -> dict[str, str]:
    img_dir.mkdir(parents=True, exist_ok=True)
    out: dict[str, str] = {}
    for li in facts["track"].get("listings", []):
        if not li.get("url"):
            continue
        dest = img_dir / f"listing{li['id']}.jpg"
        cand = visuals.og_image(li["url"])
        if cand and visuals.download_image(cand, dest):
            out[str(li["id"])] = str(dest)
    log(f"images: {len(out)}/{len(facts['track'].get('listings', []))} listing photos")
    return out


def measure(scr: dict, facts: dict, stats: dict, news_by_id: dict) -> dict:
    """Objective screens on the output. Screens, not verdicts: they catch broken
    output, not a dull or wrong-headed script."""
    shots = [sh for seg in scr["segments"] for sh in seg["shots"]]
    news_shots = [sh for seg in scr["segments"] if not script.is_chat(seg["id"])
                  for sh in seg["shots"]]
    unsourced = sum(1 for sh in news_shots if not sh.get("sources"))
    unknown = sum(1 for sh in news_shots for s in sh.get("sources", [])
                  if s not in news_by_id and not str(s).startswith("http"))
    photos = sum(1 for sh in shots if sh["visual"]["type"] in ("photo", "feature_image"))
    charts = sum(1 for sh in shots if sh["visual"]["type"] in ("chart", "board"))
    return {
        "render_ok": stats["duration_s"] > 60 and "audio:aac" in stats["streams"],
        "duration_s": round(stats["duration_s"], 1),
        "speech_s": stats["speech_s"],
        "audio_rms": round(stats["audio_rms"], 4),
        "audio_present": stats["audio_rms"] > 0.01,
        "shots": len(shots),
        "news_shots": len(news_shots),
        "news_shots_unsourced": unsourced,
        "unknown_sources": unknown,
        "photo_shots": photos,
        "chart_shots": charts,
        "words": sum(len(sh["say"].split()) for sh in shots),
        "voice_backends": stats["voice_backends"],
    }
