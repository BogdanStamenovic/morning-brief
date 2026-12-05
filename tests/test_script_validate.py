from __future__ import annotations

from morning_brief import script


def _facts():
    return {"news": {"items": [{"id": "n1", "url": "https://x/1"}]},
            "track": {"listings": [{"id": 7}]}}


def _shot(say="Hello there, this is a fine line of speech.", **v):
    return {"say": say, "visual": v or {"type": "title"}, "sources": ["n1"]}


def _script(words_per_shot=10, n=12):
    say = " ".join(["word"] * words_per_shot)
    segs = []
    for sid in script.SEGMENTS:
        segs.append({"id": sid, "title": sid, "shots": [_shot(say) for _ in range(n)]})
    return {"ticker": ["a"], "segments": segs}


def test_valid_script_passes():
    s = _script()
    assert script.validate(s, _facts(), None, {"BTC-USD"}, {"n1"}) == []


def test_unknown_source_and_missing_image_fail():
    s = _script()
    s["segments"][4]["shots"][0]["sources"] = ["n99"]
    s["segments"][5]["shots"][0]["visual"] = {"type": "photo", "news_id": "n1"}
    errs = script.validate(s, _facts(), None, set(), set())
    assert any("unknown source" in e for e in errs)
    assert any("has no image" in e for e in errs)


def test_url_in_speech_and_order():
    s = _script()
    s["segments"][0]["shots"][0]["say"] = "see https://example.com"
    s["segments"].reverse()
    errs = script.validate(s, _facts(), None, set(), set())
    assert any("URL" in e for e in errs)
    assert any("segment order" in e for e in errs)
