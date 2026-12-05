"""The motion plan: timing must match render.py's rule exactly, and the kit reader must
accept the manifest shapes the sound kit might use."""

import json
import math

import numpy as np
import soundfile as sf

from morning_brief import motion


def _wav(path, seconds, sr=24000):
    sf.write(str(path), (0.3 * np.sin(np.arange(int(seconds * sr)) / 10)).astype(np.float32), sr)


def _script():
    return {"ticker": ["a", "b"], "segments": [
        {"id": "open", "title": "GOOD MORNING", "shots": [
            {"say": "Hello.", "visual": {"type": "title"}, "lower_third": {"title": "Hi", "sub": "x"}},
            {"say": "Card.", "visual": {"type": "card", "heading": "H", "bullets": ["b1"]},
             "lower_third": {"title": "T", "sub": "S"}, "quote_of": "Someone, Somewhere"}]},
        {"id": "close", "title": "BYE", "shots": [
            {"say": "Bye.", "visual": {"type": "title"}, "lower_third": {}}]},
    ]}


def _ctx():
    return {"news_images": {}, "feature_images": [], "charts": {}, "quotes": [], "listings": {},
            "listing_images": {}, "news_by_id": {}, "feature": {"images": []},
            "date_line": "Saturday, December 5, 2026", "bug_date": "SAT 05 DEC"}


def test_plan_timing_matches_audio(tmp_path):
    durs = {"s00_00": 2.0, "s00_01": 3.3, "s01_00": 1.7}
    man = {}
    for sid, d in durs.items():
        p = tmp_path / f"{sid}.wav"
        _wav(p, d, sr=22050)  # not 24 kHz on purpose: nothing may assume the rate
        man[sid] = {"path": str(p), "duration_s": d, "backend": "test"}
    kit = motion.load_kit(motion.make_placeholder_kit(tmp_path / "kit", print))
    assert {"open_theme", "bed_loop", "outro_theme"} <= set(kit)
    plan = motion.build_plan(_script(), _ctx(), man, kit, tmp_path / "pub", 8 * 3600)

    pos = 0
    for it in plan["timeline"]:
        assert it["from"] == pos  # contiguous, no gaps or overlaps
        pos += it["frames"]
    assert pos == plan["totalFrames"]

    shots = [x for x in plan["timeline"] if x["kind"] == "shot"]
    expect = [0.7 + 2.0 + 0.35, 0.15 + 3.3 + 0.35, 0.7 + 1.7 + 0.35 + motion.OUTRO_S]
    for s, e in zip(shots, expect):
        assert s["frames"] == math.ceil(e * motion.FPS)
        info = sf.info(str(tmp_path / "pub" / s["audio"]))
        assert abs(info.frames / info.samplerate - s["frames"] / motion.FPS) < 1e-3
    assert shots[1]["quote_of"] == "Someone, Somewhere"
    assert shots[-1]["last"] and "outro_hit" in shots[-1]
    assert [x["kind"] for x in plan["timeline"]] == ["open", "shot", "shot", "bumper", "shot"]


def test_load_kit_shapes(tmp_path):
    _wav(tmp_path / "open.wav", 1.0)
    _wav(tmp_path / "whoosh_a.wav", 0.5)
    _wav(tmp_path / "bed.wav", 2.0)
    (tmp_path / "manifest.json").write_text(json.dumps([
        {"name": "open_theme", "file": "open.wav", "slam_s": 0.4},
        {"name": "bed_loop", "path": "bed.wav", "marks": {"loop_end_s": 2.0}},
    ]))
    kit = motion.load_kit(tmp_path)
    assert kit["open_theme"]["marks"]["slam_s"] == 0.4
    assert kit["bed_loop"]["marks"]["loop_end_s"] == 2.0
    assert "whoosh_a" in kit  # unlisted wavs are picked up by name
