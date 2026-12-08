from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from morning_brief import inbox, media, script
from test_script_validate import _facts, _script


def _png(p: Path) -> Path:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\0" * 64)
    return p


def test_filter_allows_plain_media_and_refuses_secret_shapes(tmp_path):
    ok = _png(tmp_path / "demo" / "screen.png")
    assert media.check(str(ok))[0]["kind"] == "image"
    assert "hidden" in media.check(str(_png(tmp_path / ".config" / "a.png")))[1]
    assert "secret" in media.check(str(_png(tmp_path / "tokens" / "a.png")))[1]
    (tmp_path / "x.env").write_text("A=1")
    assert media.check(str(tmp_path / "x.env"))[0] is None
    assert "absolute" in media.check("rel/a.png")[1]
    assert "exist" in media.check(str(tmp_path / "nope.png"))[1]
    # a symlink to a hidden file is judged by its target too
    _png(tmp_path / ".ssh" / "k.png")
    (tmp_path / "pub.png").symlink_to(tmp_path / ".ssh" / "k.png")
    assert media.check(str(tmp_path / "pub.png"))[0] is None
    # the day's inbox may live under a dot-dir (fallback out_root)
    inb = tmp_path / ".local" / "inbox"
    assert media.check(str(_png(inb / "a" / "x.png")), [inb])[0]


def test_secret_scan():
    tok = "MTA" + "x" * 21 + "." + "abcdef" + "." + "y" * 30
    assert media.secrets_in(f"the token is {tok}")
    assert media.secrets_in("ghp_" + "a" * 36)
    assert not media.secrets_in("Seventy-two percent of agents finished on time.")


@pytest.mark.skipif(subprocess.run(["which", "ffmpeg"], capture_output=True).returncode,
                    reason="ffmpeg missing")
def test_video_probe_and_cap(tmp_path):
    v = tmp_path / "clip.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=d=2:s=160x120",
                    "-f", "lavfi", "-i", "sine=d=2", "-shortest", str(v)], check=True)
    info, why = media.check(str(v))
    assert info and info["kind"] == "video" and info["has_audio"] and 1.5 < info["duration_s"] < 2.5


def _with_custom(s, seg):
    s["segments"].insert(1, seg)
    return s


def test_custom_segment_and_file_visual(tmp_path):
    img = _png(tmp_path / "shots" / "demo.png")
    say = " ".join(["word"] * 10)
    seg = {"id": "x-demo", "title": "DEMO DAY",
           "shots": [{"say": say, "visual": {"type": "file", "path": str(img)}, "sources": ["anvil-16"]}]}
    s = _with_custom(_script(), seg)
    errs = script.validate(s, _facts(), None, set(), {"n1"})
    assert errs == [], errs
    seg["shots"][0]["visual"]["path"] = str(_png(tmp_path / ".hidden" / "a.png"))
    errs = script.validate(s, _facts(), None, set(), {"n1"})
    assert any("refused" in e for e in errs)


def test_custom_segment_limits():
    say = " ".join(["word"] * 10)
    s = _script()
    for k in range(3):
        s["segments"].insert(1, {"id": f"x-{k}", "title": "T", "shots": [{"say": say, "visual": {"type": "title"}}]})
    assert any("at most" in e for e in script.validate(s, _facts(), None, set(), set()))
    s = _script()
    s["segments"].append({"id": "x-late", "title": "T", "shots": [{"say": say, "visual": {"type": "title"}}]})
    assert any("between open and close" in e for e in script.validate(s, _facts(), None, set(), set()))


def test_secret_in_script_is_refused():
    s = _script()
    s["segments"][1]["shots"][0]["visual"] = {"type": "card", "heading": "h",
                                              "bullets": ["ghp_" + "a" * 36]}
    assert any("secret" in e for e in script.validate(s, _facts(), None, set(), set()))


def test_collect_answers(tmp_path):
    d = tmp_path / "inbox" / "anvil-16"
    _png(d / "render.png")
    outside = _png(tmp_path / "elsewhere" / "plot.png")
    (d / "note.md").write_text(f"Finished the motion rig. render.png is the result; also {outside}\n"
                               f"and /home/nobody/.ssh/id_rsa.png")
    (tmp_path / "inbox" / "quiet-1").mkdir()
    (tmp_path / "inbox" / "none-2").mkdir()
    (tmp_path / "inbox" / "none-2" / "note.md").write_text("nothing\n")
    got = inbox.collect(tmp_path, ["anvil-16", "quiet-1", "none-2"], lambda m: None)
    by = {a["agent"]: a for a in got}
    assert set(by) == {"anvil-16", "none-2"}
    assert {Path(f["path"]).name for f in by["anvil-16"]["files"]} == {"render.png", "plot.png"}
    assert by["anvil-16"]["rejected"] and by["none-2"]["note"] == "nothing"


def test_live_agents_parses_list(monkeypatch):
    out = ("mech-cf (pid 2703296, /home/x)  busy newest\nmorning-brief (pid 1, /x)  busy\n"
           "hotline-80 (pid 1556, /h)  idle oldest\n")

    class R:
        stdout = out
    monkeypatch.setattr(inbox.subprocess, "run", lambda *a, **k: R())
    assert inbox.live_agents() == ["mech-cf", "hotline-80"]
