"""Assemble the show: per-shot voice, Ken Burns clips, music, ticker, final MP4.

Sync is by construction: each shot's audio is padded to exactly its clip's frame
count, so voice and picture cannot drift however long the show runs.
"""

from __future__ import annotations

import json
import math
import subprocess
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import soundfile as sf

from . import music
from .visuals import FONTS, esc, page, render_html
from .voice import SR, synth_all


def _read_wav(path: str) -> np.ndarray:
    x, sr = sf.read(path, dtype="float32", always_2d=True)
    assert sr == SR, f"{path}: expected {SR} Hz"
    return x.mean(axis=1)

Log = Callable[[str], None]
FPS = 25  # the HY350 panel is 50 Hz; 25 fps divides it, 30/60 judder (show skill notes)
INTRO_S = 6.0
SEG_LEAD_S = 0.7
SHOT_TAIL_S = 0.35
OUTRO_S = 4.0


def ff(args: list[str], log: Log | None = None) -> None:
    r = subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", *args],
                       capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"ffmpeg failed: {r.stderr[-800:]}")


def probe(path: Path) -> dict:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries",
                        "format=duration:stream=codec_type,codec_name,width,height",
                        "-of", "json", str(path)], capture_output=True, text=True, check=True)
    return json.loads(r.stdout)


def _clip(bg: Path, ov: Path, frames: int, ken_burns: bool, out: Path, zoom_in: bool) -> None:
    # Write-then-rename: a finished clip is reused on a rerun, a half-written one never is.
    if out.exists() and out.stat().st_size > 0:
        return
    final, out = out, out.with_suffix(".part.mp4")
    d = frames
    if ken_burns:
        # Upscale first: zoompan on a 1080p source jitters by whole pixels.
        z = (f"min(1+0.10*on/{d},1.10)" if zoom_in else f"1.10-0.10*on/{d}")
        vf = (f"[0:v]scale=3840:2160,zoompan=z='{z}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
              f":d={d}:s=1920x1080:fps={FPS}[b];")
    else:
        vf = f"[0:v]scale=1920:1080,fps={FPS},trim=end_frame={d}[b];"
    vf += "[b][1:v]overlay=0:0,fade=in:0:6,format=yuv420p[v]"
    ff(["-loop", "1", "-framerate", str(FPS), "-i", str(bg), "-loop", "1", "-framerate", str(FPS),
        "-i", str(ov), "-filter_complex", vf, "-map", "[v]", "-frames:v", str(d),
        "-c:v", "libx264", "-preset", "ultrafast", "-crf", "16", "-r", str(FPS), str(out)])
    out.rename(final)


def render(script: dict, jobs: list[dict], ctx: dict, cfg, workdir: Path, out_mp4: Path,
           log: Log) -> dict:
    workdir.mkdir(parents=True, exist_ok=True)
    voice_man = synth_all(cfg, [(j["id"], j["say"], j.get("speaker"), j.get("cast")) for j in jobs], workdir.parent / "voice", log)
    for j in jobs:
        speech = _read_wav(voice_man[j["id"]]["path"])
        lead = SEG_LEAD_S if j["shot_index"] == 0 else 0.15
        dur = lead + len(speech) / SR + SHOT_TAIL_S
        if j is jobs[-1]:
            dur += OUTRO_S
        frames = math.ceil(dur * FPS)
        audio = np.zeros(int(round(frames / FPS * SR)), dtype=np.float32)
        s = int(lead * SR)
        audio[s:s + len(speech)] = speech[: len(audio) - s]
        j.update(frames=frames, audio=audio, speech_s=len(speech) / SR)
    used: dict[str, int] = {}
    for m in voice_man.values():
        used[m["backend"]] = used.get(m["backend"], 0) + 1

    # ---- intro card
    intro_bg = workdir / "intro_bg.png"
    render_html(page(
        "<div class='studio'></div><div class='grid'></div><div class='content' style='top:330px'>"
        "<div class='kicker'>Your daily briefing</div><h1 class='big'>Morning Brief</h1>"
        f"<div class='date-line'>{esc(ctx['date_line'])}</div></div>"), intro_bg)
    blank_ov = workdir / "blank_ov.png"
    render_html(page("<div class='tickerband'></div>").replace("<body>", "<body class='overlay'>"),
                blank_ov, transparent=True)
    intro_frames = int(INTRO_S * FPS)

    # ---- clips
    clips = [(intro_bg, blank_ov, intro_frames, True, workdir / "c_intro.mp4", True)]
    for n, j in enumerate(jobs):
        clips.append((j["bg"], j["ov"], j["frames"], j["ken_burns"], workdir / f"c_{j['id']}.mp4",
                      n % 2 == 0))
    log(f"render: {len(clips)} clips, {sum(c[2] for c in clips) / FPS:.0f} s of video")
    with ThreadPoolExecutor(3) as ex:
        list(ex.map(lambda c: _clip(*c), clips))
    lst = workdir / "clips.txt"
    lst.write_text("".join(f"file '{c[4].resolve()}'\n" for c in clips))
    silent = workdir / "video_silent.mp4"
    ff(["-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(silent)])

    # ---- audio: voice + ducked bed + stings
    voice_track = np.concatenate([np.zeros(int(round(intro_frames / FPS * SR)), np.float32)]
                                 + [j["audio"] for j in jobs])
    total = len(voice_track)
    bed = music.bed(total / SR + 1)[:total]
    mix = music.duck(bed, voice_track) + voice_track
    st = music.sting(INTRO_S + 1.5)
    mix[:len(st)] += 0.55 * st[: total]
    pos = int(round(intro_frames / FPS * SR))
    for j in jobs:
        if j["shot_index"] == 0 and j["seg_index"] > 0:
            sg = music.stinger()
            mix[pos:pos + len(sg)] += 0.28 * sg[: total - pos]
        pos += len(j["audio"])
    # Fade the bed out over the outro.
    fo = int(OUTRO_S * SR)
    mix[-fo:] *= np.linspace(1, 0, fo)
    peak = float(np.max(np.abs(mix)))
    mix = mix / peak * 0.95 if peak > 0.95 else mix
    wav = workdir / "mix.wav"
    sf.write(str(wav), mix, SR)

    # ---- final: ticker + label + audio
    ticker = workdir / "ticker.txt"
    items = [t.strip() for t in script.get("ticker", []) if t.strip()]
    ticker.write_text(("     •     ".join(items) + "     •     ") * 3)
    label = workdir.parent / "frames" / "ticker_label.png"
    font = FONTS / "Inter.ttf"
    vf = (f"[0:v]drawtext=fontfile='{font}':textfile='{ticker}':expansion=none:fontsize=34:fontcolor=white:"
          f"y=h-64+12:x='w-mod(t*130\\,w+tw)'[t];[t][2:v]overlay=0:H-64[v]")
    ff(["-i", str(silent), "-i", str(wav), "-i", str(label), "-filter_complex", vf,
        "-map", "[v]", "-map", "1:a", "-c:v", "libx264", "-preset", "veryfast", "-crf", "21",
        "-pix_fmt", "yuv420p", "-r", str(FPS), "-c:a", "aac", "-b:a", "160k", "-ar", "48000",
        "-movflags", "+faststart", "-shortest", str(out_mp4)])
    info = probe(out_mp4)
    log(f"render: wrote {out_mp4} ({out_mp4.stat().st_size / 1e6:.1f} MB)")
    return {
        "duration_s": float(info["format"]["duration"]),
        "streams": [s["codec_type"] + ":" + s["codec_name"] for s in info["streams"]],
        "voice_backends": used,
        "speech_s": round(sum(j["speech_s"] for j in jobs), 1),
        "shots": len(jobs),
        "audio_rms": float(np.sqrt(np.mean(mix ** 2))),
    }
