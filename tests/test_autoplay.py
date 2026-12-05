import json
import subprocess

from morning_brief import deliver


def _fake_show(calls, status=None, video_rc=0):
    def run(args):
        calls.append(args[0])
        if args[0] == "status":
            return subprocess.CompletedProcess(args, 0, json.dumps(status or {}), "")
        return subprocess.CompletedProcess(args, video_rc, "", "off")
    return run


def test_auto_plays_once_then_stands_down(tmp_path, monkeypatch):
    v = tmp_path / "morning-brief-2026-12-06.mp4"
    v.write_bytes(b"x")
    calls: list = []
    monkeypatch.setattr(deliver, "_show", _fake_show(calls))
    assert deliver.play(v, None, lambda m: None, how="auto")
    assert calls.count("video") == 1 and deliver.was_played(tmp_path)
    assert deliver.play(v, None, lambda m: None, how="auto")
    assert calls.count("video") == 1


def test_manual_play_blocks_auto(tmp_path, monkeypatch):
    v = tmp_path / "morning-brief-2026-12-06.mp4"
    v.write_bytes(b"x")
    calls: list = []
    monkeypatch.setattr(deliver, "_show", _fake_show(calls))
    deliver.play(v, None, lambda m: None)
    deliver.play(v, None, lambda m: None, how="auto")
    assert calls.count("video") == 1


def test_auto_does_not_cut_in(tmp_path, monkeypatch):
    v = tmp_path / "morning-brief-2026-12-06.mp4"
    v.write_bytes(b"x")
    calls: list = []
    monkeypatch.setattr(deliver, "_show", _fake_show(calls, {"alive": True, "phase": "playing"}))
    assert not deliver.play(v, None, lambda m: None, how="auto")
    assert "video" not in calls and not deliver.was_played(tmp_path)


def test_failed_play_leaves_no_marker(tmp_path, monkeypatch):
    v = tmp_path / "morning-brief-2026-12-06.mp4"
    v.write_bytes(b"x")
    monkeypatch.setattr(deliver, "_show", _fake_show([], video_rc=1))
    assert not deliver.play(v, None, lambda m: None)
    assert not deliver.was_played(tmp_path)
