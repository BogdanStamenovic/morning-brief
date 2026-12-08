"""The animated renderer: a day's data -> a Remotion render plan -> MP4.

The broadcast package itself (open, bumpers, lower thirds, charts, ticker, outro) is the
Remotion project in `motion/`. This module only builds `plan.json` and the public dir it
points at, runs `remotion render`, and probes the result. brief.py falls back to the
ffmpeg renderer (render.py) when anything here fails.

Sync is by construction, as in render.py: each shot's length comes from its own voice
line (lead 0.15 s, 0.7 s on a segment's first shot, plus a 0.35 s tail), and each
shot's audio is written padded to exactly that many frames, so the voice cannot drift
from the picture however long the show runs.
"""

from __future__ import annotations

import json
import math
import os
import re
import shutil
import subprocess
import time
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import soundfile as sf

from . import media
from .visuals import FONTS

Log = Callable[[str], None]
FPS = 25
W, H = 1920, 1080
SEG_LEAD_S = 0.7
SHOT_LEAD_S = 0.15
SHOT_TAIL_S = 0.35
OUTRO_S = 4.0
CLIP_GAP_S = 0.4
BUMPER_FRAMES = 50  # 2.0 s title wipe between segments
L3_IN_FRAME = 8  # lower thirds start entering this many frames into a shot
TZ = ZoneInfo("Europe/Belgrade")

MOTION_DIR = Path(__file__).resolve().parents[2] / "motion"
SOUND_DIR = Path.home() / ".local/share/morning-brief/sound"


# ---------------------------------------------------------------- sound kit

BED_GAP_LUFS = -25.0
BED_DUCK_LUFS = -33.0


def measure_lufs(p: Path) -> float:
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(p), "-af", "ebur128",
                        "-f", "null", "-"], capture_output=True, text=True)
    m = re.findall(r"I:\s+(-?[\d.]+) LUFS", r.stderr)
    return float(m[-1]) if m else -16.0


def _wav_info(p: Path) -> float:
    i = sf.info(str(p))
    return i.frames / i.samplerate


def make_placeholder_kit(dest: Path, log: Log) -> Path:
    """Export the procedural music.py sounds (plus a few synthesised effects) as a kit
    with the same manifest schema the real sound kit uses."""
    from . import music

    man_path = dest / "manifest.json"
    if man_path.exists():
        return dest
    dest.mkdir(parents=True, exist_ok=True)
    sr = music.SR
    rng = np.random.default_rng(3)

    def noise(sec: float) -> np.ndarray:
        x = rng.standard_normal(int(sec * sr))
        return np.convolve(x, np.ones(6) / 6, mode="same")

    def norm(x: np.ndarray, peak: float = 0.9) -> np.ndarray:
        return (x / (np.max(np.abs(x)) + 1e-9) * peak).astype(np.float32)

    sounds: dict[str, dict] = {}

    def put(name: str, x: np.ndarray, **marks: float) -> None:
        sf.write(str(dest / f"{name}.wav"), x, sr)
        sounds[name] = {"file": f"{name}.wav", "duration_s": round(len(x) / sr, 3),
                        "marks": marks}

    # open: a 1.4 s swell in front of music.sting(), whose own hit lands 2.2 s in.
    pre = 1.4
    t = np.arange(int(pre * sr)) / sr
    swell = noise(pre) * (t / pre) ** 2 * 0.12
    open_theme = np.concatenate([swell, music.sting(8.6)])
    put("open_theme", norm(open_theme), slam_s=pre + 2.2)

    # bed: the progression is 20 s long; take the second cycle so the tails of the
    # previous cycle are already in it and the loop point is seamless.
    cycle = 8 * 4 * music.BEAT
    full = music.bed(2 * cycle + 1)
    put("bed_loop", norm(full[int(cycle * sr):int(2 * cycle * sr)], 0.8),
        loop_start_s=0.0, loop_end_s=round(cycle, 3))

    put("segment_sting_1", norm(music.stinger()))
    alt = np.zeros(int(1.4 * sr))
    for k, m in enumerate((62, 69, 74)):
        s = int(k * 0.11 * sr)
        n = music._tone(music._hz(m), 1.1, harmonics=4) * np.exp(-np.arange(int(1.1 * sr)) / sr * 4)
        alt[s:s + len(n)] += 0.3 * n[: len(alt) - s]
    put("segment_sting_2", norm(alt))

    for k, (dur, up) in enumerate(((0.55, True), (0.4, False)), start=1):
        t = np.arange(int(dur * sr)) / sr
        env = np.sin(np.pi * t / dur) ** 2
        x = noise(dur)
        # a crude moving band: mix a smoothed and a raw noise with a moving weight
        smooth = np.convolve(x, np.ones(24) / 24, mode="same")
        w = t / dur if up else 1 - t / dur
        put(f"whoosh_{k}", norm((w * x + (1 - w) * smooth * 3) * env, 0.6))

    tt = np.arange(int(0.8 * sr)) / sr
    boom = np.sin(2 * np.pi * (40 + 90 * np.exp(-tt * 18)) * tt) * np.exp(-tt * 5)
    put("hit_1", norm(boom + 0.05 * noise(0.8) * np.exp(-tt * 30)))
    t = np.arange(int(1.6 * sr)) / sr
    put("riser_1", norm(noise(1.6) * (t / 1.6) ** 3 + 0.2 * np.sin(2 * np.pi * (200 + 600 * t / 1.6) * t) * (t / 1.6) ** 2, 0.6))
    tk = np.arange(int(0.03 * sr)) / sr
    put("ticker_tick", norm(np.sin(2 * np.pi * 2400 * tk) * np.exp(-tk * 300), 0.3))
    alert = np.zeros(int(1.5 * sr))
    for k, m in enumerate((81, 76, 81, 76)):
        s = int(k * 0.2 * sr)
        n = music._tone(music._hz(m), 0.18, harmonics=3) * music._env(int(0.18 * sr), 0.005, 0.05)
        alert[s:s + len(n)] += n
    put("breaking_alert", norm(alert, 0.7))
    put("outro_theme", norm(music.sting(7.0)), hit_s=2.2)

    man = {"schema": 1, "placeholder": True, "sample_rate": sr, "sounds": sounds}
    man_path.write_text(json.dumps(man, indent=1))
    log(f"motion: wrote placeholder sound kit to {dest}")
    return dest


def load_kit(kit_dir: Path) -> dict[str, dict]:
    """Return {name: {path, duration_s, marks}} from a kit dir. Tolerant of manifest
    shape: a {"sounds": {...}} or {"files": {...}} map, a list of entries, or a flat
    {name: entry} map; marks either under "marks" or as *_s keys on the entry. Wavs in
    the dir that the manifest does not list are picked up by file name."""
    out: dict[str, dict] = {}
    man_path = kit_dir / "manifest.json"
    if not man_path.exists():
        return out
    try:
        man = json.loads(man_path.read_text())
    except ValueError:
        return out
    if isinstance(man, list):
        man = {"sounds": man}
    entries = man.get("sounds") or man.get("files") or man.get("assets") or man
    if isinstance(entries, list):
        entries = {str(e.get("name") or e.get("id") or Path(e.get("file", e.get("path", "x"))).stem): e
                   for e in entries if isinstance(e, dict)}
    top_marks = man.get("marks") if isinstance(man.get("marks"), dict) else {}
    for name, e in entries.items() if isinstance(entries, dict) else []:
        if isinstance(e, str):
            e = {"file": e}
        if not isinstance(e, dict):
            continue
        f = e.get("file") or e.get("path") or f"{name}.wav"
        p = Path(f) if Path(f).is_absolute() else kit_dir / f
        if not p.exists():
            continue
        name = Path(name).stem
        marks = dict(e.get("marks") or {})
        marks.update({k: v for k, v in e.items() if k.endswith("_s") and isinstance(v, (int, float))
                      and k != "duration_s"})
        if isinstance(top_marks.get(name), dict):
            marks.update(top_marks[name])
        lufs = (e.get("loudness") or {}).get("lufs_i") if isinstance(e.get("loudness"), dict) else None
        out[name] = {"path": p, "duration_s": float(e.get("duration_s") or _wav_info(p)),
                     "marks": marks, "lufs": lufs if isinstance(lufs, (int, float)) else None}
    for p in kit_dir.glob("*.wav"):
        if p.stem not in out:
            out[p.stem] = {"path": p, "duration_s": _wav_info(p), "marks": {}, "lufs": None}
    return out


def resolve_kit(cfg, log: Log) -> tuple[dict[str, dict], str]:
    real_dir = Path(cfg.values.get("sound_dir") or SOUND_DIR)
    placeholder = make_placeholder_kit(cfg.out_root.parent / "sound-placeholder", log)
    kit = load_kit(placeholder)
    real = load_kit(real_dir)
    if real:
        # The real kit wins per sound; anything it lacks comes from the placeholder.
        for prefix in ("open_theme", "bed_loop", "segment_sting", "whoosh", "hit", "riser",
                       "ticker_tick", "breaking_alert", "outro_theme"):
            if any(k.startswith(prefix) for k in real):
                kit = {k: v for k, v in kit.items() if not k.startswith(prefix)}
        kit.update(real)
        log(f"motion: sound kit {real_dir} ({len(real)} sounds)")
        return kit, str(real_dir)
    log("motion: no sound kit manifest; using the placeholder kit")
    return kit, str(placeholder)


# ---------------------------------------------------------------- plan

def _link(src: Path, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists():
        if dest.stat().st_size == src.stat().st_size:
            return
        dest.unlink()
    try:
        os.link(src, dest)
    except OSError:
        shutil.copy2(src, dest)


def _blurred(src: Path, dest: Path) -> None:
    """The parallax background: a small, heavily blurred, darkened copy, so the browser
    never runs a CSS blur filter per frame."""
    if dest.exists():
        return
    from PIL import Image, ImageEnhance, ImageFilter

    im = Image.open(src).convert("RGB")
    im.thumbnail((640, 640))
    im = im.filter(ImageFilter.GaussianBlur(14))
    im = ImageEnhance.Brightness(im).enhance(0.5)
    dest.parent.mkdir(parents=True, exist_ok=True)
    im.save(dest, "JPEG", quality=85)


def _price(v: float | None) -> str:
    if v is None:
        return "?"
    return f"{v:,.4f}" if v < 10 else f"{v:,.2f}" if v < 1000 else f"{v:,.0f}"


def _quote(q: dict) -> dict:
    return {"symbol": q["symbol"], "label": q["label"], "last": q.get("last"),
            "change_pct": q.get("change_pct"), "month_pct": q.get("month_pct"),
            "change_since": q.get("change_since"), "currency": q.get("currency") or "",
            "as_of": q.get("as_of"), "series": [c for _, c in q.get("series", [])],
            "times": [t for t, _ in q.get("series", [])]}


ROLE_LABELS = {"anchor": "Anchor", "coanchor": "Co-anchor", "male": "Guest", "female": "Guest",
               "guest_male": "Guest", "guest_female": "Guest"}


def _on_screen(shot: dict, s0: int, s1: int) -> dict:
    """What the graphics may show of the spoken text: never raw [S1] tags or
    nonverbals. Dialogue turns get a share of the speech window in proportion to
    their word count (the voice gives no per-turn timings)."""
    from .speech import GUESTS, plain, strip_nonverbals, turns

    say = shot.get("say", "")
    tt = [(tag, strip_nonverbals(chunk)) for tag, chunk in turns(say)]
    tt = [(tag, c) for tag, c in tt if c]
    cast = shot.get("cast") or {}
    names = shot.get("cast_names") or {}
    total = sum(len(c.split()) for _, c in tt) or 1
    out_turns, acc = [], float(s0)
    for tag, c in tt:
        role = cast.get(tag, "anchor" if tag == "S1" else "coanchor")
        guest = role in GUESTS
        name = names.get(tag) or (shot.get("quote_of") if guest else None) or ROLE_LABELS.get(role, tag)
        a = acc
        acc += len(c.split()) / total * (s1 - s0)
        out_turns.append({"tag": tag, "role": role, "guest": guest, "name": name, "text": c,
                          "from": int(round(a)), "to": int(round(acc))})
    return {"text": plain(say), "turns": out_turns}


def build_plan(scr: dict, ctx: dict, voice_man: dict, kit: dict, pub: Path,
               clock_start_s: int) -> dict:
    """Lay out the whole show in frames. Every path in the plan is relative to `pub`."""
    pub.mkdir(parents=True, exist_ok=True)

    def asset(src: str | Path | None, sub: str) -> str | None:
        if not src or not Path(src).exists():
            return None
        src = Path(src)
        rel = f"{sub}/{src.name}"
        _link(src, pub / rel)
        return rel

    def photo(src: str | None) -> dict | None:
        rel = asset(src, "img")
        if not rel:
            return None
        blur_rel = f"img/blur_{Path(rel).name}"
        _blurred(Path(src), pub / blur_rel)
        return {"src": rel, "blur": blur_rel}

    for f in ("Inter.ttf", "Oswald.ttf"):
        _link(FONTS / f, pub / "fonts" / f)

    sounds: dict[str, dict] = {}
    for name, s in kit.items():
        rel = f"sound/{Path(s['path']).name}"
        _link(Path(s["path"]), pub / rel)
        sounds[name] = {"src": rel, "frames": math.ceil(s["duration_s"] * FPS), "marks": s["marks"],
                        "lufs": s.get("lufs")}

    def pick(prefix: str, k: int = 0) -> str | None:
        names = sorted(n for n in sounds if n.startswith(prefix))
        return names[k % len(names)] if names else None

    def mark(name: str | None, keys: tuple[str, ...], default: float) -> float:
        m = sounds.get(name or "", {}).get("marks", {})
        for k in keys:
            if isinstance(m.get(k), (int, float)):
                return float(m[k])
        return default

    def at_peak(name: str | None, frame: int, keys: tuple[str, ...] = ("hit_s", "peak_s")) -> int:
        """Start frame so the sound's hit (or, without a mark, its middle) lands on `frame`."""
        if not name:
            return frame
        f = int(round(mark(name, keys, sounds[name]["frames"] / FPS / 2) * FPS))
        return max(0, frame - f)

    quotes = {q["symbol"]: q for q in ctx["quotes"]}
    slam_s = float(sounds.get("open_theme", {}).get("marks", {}).get("slam_s", 3.6))
    open_frames = int(round(min(12.0, max(8.0, slam_s + 5.5)) * FPS))

    timeline: list[dict] = [{"kind": "open", "from": 0, "frames": open_frames,
                             "slam": int(round(slam_s * FPS))}]
    sfx: list[dict] = []
    if "open_theme" in sounds:
        sfx.append({"sound": "open_theme", "from": 0, "volume": 0.95})
    speech: list[list[int]] = []
    pos = open_frames
    n_segs = len(scr["segments"])
    n_shots = sum(len(s["shots"]) for s in scr["segments"])
    shot_no = 0
    for si, seg in enumerate(scr["segments"]):
        featured = seg["id"] == "feature"
        if si > 0:
            timeline.append({"kind": "bumper", "from": pos, "frames": BUMPER_FRAMES,
                             "title": seg["title"], "seg": seg["id"], "featured": featured,
                             "index": si, "accent": seg.get("accent")})
            sting = "breaking_alert" if featured and "breaking_alert" in sounds else pick("segment_sting", si)
            # the title lands about 14 frames into the bumper; the red panel crosses at -4
            if sting:
                hit = at_peak(sting, pos + 14) if sting != "breaking_alert" else pos - 2
                sfx.append({"sound": sting, "from": hit, "volume": 0.5})
            w = pick("whoosh", si)
            if w:
                sfx.append({"sound": w, "from": at_peak(w, pos - 4), "volume": 0.45})
            pos += BUMPER_FRAMES
        for k, shot in enumerate(seg["shots"]):
            shot_no += 1
            sid = f"s{si:02d}_{k:02d}"
            vm = voice_man[sid]
            wav, sr = sf.read(vm["path"], dtype="float32", always_2d=True)
            wav = wav.mean(axis=1)
            dur = len(wav) / sr
            lead = SEG_LEAD_S if k == 0 else SHOT_LEAD_S
            last = shot_no == n_shots
            # A video file plays in full, with its own sound, after the anchor's intro.
            clip = None
            fv = shot["visual"]
            if fv.get("type") == "file" and media.kind(fv.get("path", "")) == "video" and not last:
                pr = media.probe(Path(fv["path"]))
                if pr.get("video") and pr.get("duration_s"):
                    clip = {"src": asset(fv["path"], "clip"), "seconds": pr["duration_s"],
                            "audio": pr["audio"]}
            clip_s = (CLIP_GAP_S + clip["seconds"]) if clip and clip["src"] else 0.0
            total = lead + dur + clip_s + SHOT_TAIL_S + (OUTRO_S if last else 0.0)
            frames = math.ceil(total * FPS)
            padded = np.zeros(int(round(frames / FPS * sr)), dtype=np.float32)
            s0 = int(round(lead * sr))
            padded[s0:s0 + len(wav)] = wav[: len(padded) - s0]
            audio_rel = f"voice/{sid}.wav"
            (pub / "voice").mkdir(parents=True, exist_ok=True)
            sf.write(str(pub / audio_rel), padded, sr, subtype="PCM_16")
            speech.append([pos + int(round(lead * FPS)), pos + int(round((lead + dur) * FPS))])
            if clip_s:
                # The bed ducks under the clip's own sound as it does under speech.
                c0 = int(round((lead + dur + CLIP_GAP_S) * FPS))
                speech.append([pos + c0, pos + c0 + int(round(clip["seconds"] * FPS))])

            v = shot["visual"]
            t = v["type"]
            vis: dict = {"type": t}
            credit = None
            if t == "photo":
                vis.update(photo=photo(ctx["news_images"].get(v.get("news_id"))))
                credit = ctx["news_by_id"].get(v.get("news_id"), {}).get("source")
            elif t == "feature_image":
                imgs = ctx["feature_images"]
                src = imgs[v["index"]] if v["index"] < len(imgs) else None
                vis.update(type="photo", photo=photo(src))
                fi = ctx["feature"].get("images", [])
                credit = fi[v["index"]].get("credit") if v["index"] < len(fi) else None
            elif t == "chart":
                q = quotes.get(v["id"])
                vis.update(quote=_quote(q) if q else None)
            elif t == "board":
                vis.update(quotes=[_quote(q) for q in ctx["quotes"]],
                           since=ctx["quotes"][0].get("change_since") if ctx["quotes"] else "")
            elif t == "agents":
                vis.update(rows=[{"name": r.get("name", ""), "line": r.get("line", "")}
                                 for r in v.get("rows", [])[:6]])
            elif t == "listing":
                li = ctx["listings"].get(v["id"]) or {}
                vis.update(price=li.get("price"), price_text=_price(li.get("price")),
                           currency=li.get("currency") or "", title=(li.get("title") or "")[:110],
                           state=li.get("page_state") or "unknown", source=li.get("source") or "",
                           img=asset(ctx["listing_images"].get(v["id"]), "img"))
            elif t == "card":
                vis.update(heading=v.get("heading", ""), bullets=v.get("bullets", [])[:5])
            elif t == "file":
                if clip_s:
                    c0 = int(round((lead + dur + CLIP_GAP_S) * FPS))
                    parts = Path(v["path"]).parts
                    if "inbox" in parts and parts.index("inbox") + 1 < len(parts):
                        credit = parts[parts.index("inbox") + 1]  # the agent that sent it
                    vis = {"type": "clip", "src": clip["src"], "from": c0,
                           "frames": int(round(clip["seconds"] * FPS)), "audio": clip["audio"],
                           "name": Path(v["path"]).name}
                else:
                    vis = {"type": "photo", "photo": photo(v.get("path"))
                           if media.kind(v.get("path", "")) == "image" else None}
            if vis["type"] == "photo" and not vis.get("photo"):
                vis = {"type": "title"}
            l3 = shot.get("lower_third") or {}
            item = {"kind": "shot", "id": sid, "from": pos, "frames": frames, "seg": seg["id"],
                    "seg_title": seg["title"], "seg_index": si, "shot_index": k,
                    "featured": featured, "last": last, "audio": audio_rel, "accent": seg.get("accent"),
                    "speech": [int(round(lead * FPS)), int(round((lead + dur) * FPS))],
                    "visual": vis, "lower_third": {"title": l3.get("title", ""), "sub": l3.get("sub", "")},
                    "credit": credit, "quote_of": shot.get("quote_of"),
                    "speaker": shot.get("speaker") or "anchor",
                    **_on_screen(shot, int(round(lead * FPS)), int(round((lead + dur) * FPS)))}
            timeline.append(item)
            has_l3 = vis["type"] != "title" and not last and (l3.get("title") or l3.get("sub"))
            if has_l3:
                w = pick("whoosh", shot_no)
                if w:
                    sfx.append({"sound": w, "from": at_peak(w, pos + L3_IN_FRAME + 5), "volume": 0.25})
            if vis["type"] in ("chart", "board"):
                h = pick("hit")
                if h:
                    sfx.append({"sound": h, "from": pos + (60 if vis["type"] == "chart" else 12),
                                "volume": 0.35})
            pos += frames

    total = pos
    outro = timeline[-1]
    if "outro_theme" in sounds:
        ot = sounds["outro_theme"]
        start = max(outro["from"], total - ot["frames"])
        sfx.append({"sound": "outro_theme", "from": start, "volume": 0.6})
        outro["outro_hit"] = start - outro["from"] + int(round(
            mark("outro_theme", ("hit_s", "final_hit_s", "slam_s"), 2.2) * FPS))
    else:
        outro["outro_hit"] = outro["frames"] - 3 * FPS

    bed = sounds.get("bed_loop")
    bed_plan = None
    if bed:
        m = bed["marks"]
        # Gains from the bed's loudness, so a -24 LUFS mastered bed and the -15 LUFS
        # placeholder both sit at about BED_GAP_LUFS in gaps and BED_DUCK_LUFS under speech
        # (the Kokoro voice measures about -19 LUFS).
        lufs = bed.get("lufs")
        if lufs is None:
            lufs = measure_lufs(pub / bed["src"])
        high = min(1.0, 10 ** ((BED_GAP_LUFS - lufs) / 20))
        low = min(high, 10 ** ((BED_DUCK_LUFS - lufs) / 20))
        bed_plan = {"sound": "bed_loop", "from": max(0, int(round(slam_s * FPS)) + 2 * FPS),
                    "to": total, "loop_start": int(round(float(m.get("loop_start_s", 0)) * FPS)),
                    "loop_end": int(round(float(m.get("loop_end_s", bed["frames"] / FPS)) * FPS)),
                    "high": round(high, 3), "low": round(low, 3), "fade_out_from": outro["from"] + outro["speech"][1]}

    return {
        "fps": FPS, "width": W, "height": H, "totalFrames": total,
        "date_line": ctx["date_line"], "bug_date": ctx["bug_date"],
        "clock_start_s": clock_start_s,
        "ticker": [t.strip() for t in scr.get("ticker", []) if t.strip()],
        "feature_title": (ctx["feature"] or {}).get("title"),
        "timeline": timeline, "speech": speech, "sounds": sounds, "sfx": sfx, "bed": bed_plan,
    }


# ---------------------------------------------------------------- render

def probe(path: Path) -> dict:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                        "format=duration,size:stream=codec_type,codec_name,width,height,r_frame_rate",
                        "-of", "json", str(path)], capture_output=True, text=True, check=True)
    return json.loads(r.stdout)


def audio_rms(path: Path) -> float:
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-vn",
                        "-af", "volumedetect", "-f", "null", "-"], capture_output=True, text=True)
    m = re.search(r"mean_volume:\s*(-?[\d.]+) dB", r.stderr)
    return 10 ** (float(m.group(1)) / 20) if m else 0.0


TMP_NEED = 2e9  # Remotion's audio mixing and bundle need ~1 GB; keep headroom


def pick_tmp(cfg, log: Log) -> Path:
    """Remotion's temp dir: the configured one, else /mnt/offload's, else /tmp (RAM),
    whichever first has TMP_NEED free. /mnt/offload is shared and filled to 0 bytes once
    during development (2026-12-05 05:10), which killed a render mid-way."""
    cands = [cfg.values.get("motion_tmp"), cfg.out_root.parent / "tmp", "/tmp/morning-brief-motion"]
    for c in [Path(c) for c in cands if c]:
        try:
            c.mkdir(parents=True, exist_ok=True)
            if shutil.disk_usage(c).free >= TMP_NEED:
                return c
            log(f"motion: {c} has under {TMP_NEED / 1e9:.0f} GB free, trying the next temp dir")
        except OSError:
            continue
    raise RuntimeError("no temp dir with enough free space for Remotion")


def clock_start(cfg, date: str) -> int:
    """Seconds after midnight (Belgrade) shown by the on-air clock at frame 0: the
    configured `motion_clock_start` (HH:MM), else the time of the render if it is the
    brief's own day, else 08:30 (the scheduled play time)."""
    hhmm = cfg.values.get("motion_clock_start", "recorded")
    if hhmm == "recorded":
        # Encoded as -(seconds+1): Brief.tsx shows "RECORDED HH:MM" instead of ticking.
        now = datetime.now(TZ)
        return -(now.hour * 3600 + now.minute * 60 + 1)
    if not hhmm or hhmm == "render":
        now = datetime.now(TZ)
        if now.strftime("%Y-%m-%d") == date:
            return now.hour * 3600 + now.minute * 60 + now.second
        hhmm = "08:30"
    h, m = (int(x) for x in str(hhmm).split(":")[:2])
    return h * 3600 + m * 60


def render(scr: dict, ctx: dict, cfg, day: Path, out_mp4: Path, log: Log,
           date: str | None = None) -> dict:
    """Synthesise (or reuse) the voice, build the plan, run Remotion. Raises on any
    failure; the caller falls back to render.py."""
    from .voice import synth_all

    node_modules = MOTION_DIR / "node_modules" / "@remotion" / "cli"
    if not node_modules.exists():
        raise RuntimeError(f"Remotion is not installed ({node_modules} missing; run ownbox update)")
    items = [(f"s{si:02d}_{k:02d}", sh["say"], sh.get("speaker"), sh.get("cast"))
             for si, seg in enumerate(scr["segments"])
             for k, sh in enumerate(seg["shots"])]
    voice_man = synth_all(cfg, items, day / "voice", log)

    t0 = time.time()
    kit, kit_src = resolve_kit(cfg, log)
    work = day / "motion"
    pub = work / "public"
    if pub.exists():
        shutil.rmtree(pub)
    date = date or day.name
    plan = build_plan(scr, ctx, voice_man, kit, pub, clock_start(cfg, date))
    plan_path = work / "plan.json"
    plan_path.write_text(json.dumps(plan, ensure_ascii=False, indent=1, default=str))
    log(f"motion: plan {plan['totalFrames']} frames ({plan['totalFrames'] / FPS:.0f} s), "
        f"{sum(1 for x in plan['timeline'] if x['kind'] == 'shot')} shots, {len(plan['sfx'])} sfx "
        f"({time.time() - t0:.1f} s)")

    tmp = pick_tmp(cfg, log)
    free_out = shutil.disk_usage(out_mp4.parent).free
    if free_out < 400e6:
        raise RuntimeError(f"only {free_out / 1e6:.0f} MB free next to {out_mp4}")
    env = dict(os.environ, TMPDIR=str(tmp), REMOTION_DISABLE_TELEMETRY="1")
    part = out_mp4.with_suffix(".motion.part.mp4")
    conc = str(cfg.values.get("motion_concurrency") or 8)
    cmd = ["npx", "--no-install", "remotion", "render", "src/index.ts", "Brief", str(part),
           f"--props={plan_path}", f"--public-dir={pub}", f"--concurrency={conc}",
           "--image-format=jpeg", "--jpeg-quality=88", "--x264-preset=veryfast", "--crf=20",
           "--audio-codec=aac", "--audio-bitrate=192k", "--log=info", "--timeout=120000"]
    browser = cfg.values.get("motion_browser")
    if browser:
        cmd.append(f"--browser-executable={browser}")
    t1 = time.time()
    log(f"motion: rendering with Remotion, concurrency {conc}")
    logf = work / "remotion.log"
    with logf.open("w") as lf:
        r = subprocess.run(cmd, cwd=MOTION_DIR, env=env, stdout=lf, stderr=subprocess.STDOUT,
                           timeout=int(cfg.values.get("motion_timeout_s") or 2700))
    if r.returncode != 0 or not part.exists():
        tail = logf.read_text()[-1500:]
        raise RuntimeError(f"remotion render failed (exit {r.returncode}): {tail}")
    part.replace(out_mp4)
    render_s = time.time() - t1
    if not cfg.values.get("motion_keep_public"):
        # plan.json stays for inspection; the public dir is only copies and padded audio.
        shutil.rmtree(pub, ignore_errors=True)
    info = probe(out_mp4)
    dur = float(info["format"]["duration"])
    log(f"motion: wrote {out_mp4} ({out_mp4.stat().st_size / 1e6:.1f} MB, {dur:.0f} s) "
        f"in {render_s:.0f} s")
    backends: dict[str, int] = {}
    for m in voice_man.values():
        backends[m["backend"]] = backends.get(m["backend"], 0) + 1
    return {
        "renderer": "motion",
        "duration_s": dur,
        "streams": [s["codec_type"] + ":" + s["codec_name"] for s in info["streams"]],
        "voice_backends": backends,
        "speech_s": round(sum(m["duration_s"] for m in voice_man.values()), 1),
        "shots": len(items),
        "audio_rms": audio_rms(out_mp4),
        "render_s": round(render_s, 1),
        "plan_frames": plan["totalFrames"],
        "sound_kit": kit_src,
        "size_mb": round(out_mp4.stat().st_size / 1e6, 1),
    }


def ctx_from_day(cfg, day: Path, date: str | None = None) -> tuple[dict, dict]:
    """Rebuild (script, ctx) from a finished day dir, the same ctx brief.run builds, so
    a day can be re-rendered without rerunning the pipeline."""
    date = date or day.name
    facts = json.loads((day / "facts.json").read_text())
    assets = json.loads((day / "assets.json").read_text())
    scr = json.loads((day / "script.json").read_text())
    fp = cfg.features_dir / f"{date}.json"
    feature = json.loads(fp.read_text()) if fp.exists() else None
    d = datetime.strptime(date, "%Y-%m-%d")
    ctx = {
        "news_images": assets["news"],
        "feature_images": assets["feature"],
        "charts": assets["charts"],
        "quotes": facts["markets"]["quotes"],
        "listings": {li["id"]: li for li in facts["track"].get("listings", [])},
        "listing_images": {int(k): v for k, v in assets.get("listings", {}).items()},
        "news_by_id": {i["id"]: i for i in facts["news"]["items"]},
        "feature": feature or {"images": []},
        "date_line": d.strftime("%A, %B %-d, %Y"),
        "bug_date": d.strftime("%a %d %b").upper(),
    }
    return scr, ctx
