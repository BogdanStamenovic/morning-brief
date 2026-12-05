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


def _quote_script(say, speaker="male"):
    s = _script()
    s["segments"][3]["shots"][0].update(say=say, speaker=speaker, quote_of="Matthew Prince")
    return s


FEATURE = {"facts": [{"text": "He posted: 'Do not ignore this. Do not underestimate it.'",
                      "source": "https://x/1"}], "images": []}


def test_verbatim_quote_passes_despite_typography():
    s = _quote_script("“Do not ignore this — do not underestimate it.”")
    errs = script.validate(s, _facts(), FEATURE, set(), set())
    assert not any("quote" in e for e in errs), errs


def test_invented_quote_fails():
    s = _quote_script("We are all doomed, sell everything.")
    errs = script.validate(s, _facts(), FEATURE, set(), set())
    assert any("not verbatim" in e for e in errs)


def test_quote_needs_non_anchor_voice():
    s = _quote_script("Do not ignore this.", speaker="anchor")
    errs = script.validate(s, _facts(), FEATURE, set(), set())
    assert any("guest voice" in e for e in errs)


def _set_shot(s, **kw):
    s["segments"][3]["shots"][0].update(kw)
    return s


def test_dialogue_with_verbatim_guest_passes():
    s = _set_shot(_script(), say="[S1] What did he say? (sighs) [S2] Do not ignore this.",
                  cast={"S1": "anchor", "S2": "guest_male"}, quote_of="Matthew Prince")
    errs = script.validate(s, _facts(), FEATURE, set(), set())
    assert not any("S2" in e or "dialogue" in e or "quote" in e for e in errs), errs


def test_dialogue_guest_invented_and_missing_cast_fail():
    s = _set_shot(_script(), say="[S1] Hi. [S2] I made this up.",
                  cast={"S1": "anchor", "S2": "guest_male"}, quote_of="Matthew Prince")
    assert any("not verbatim" in e for e in script.validate(s, _facts(), FEATURE, set(), set()))
    s = _set_shot(_script(), say="[S1] Hi. [S2] Hello.", cast={"S1": "anchor"})
    assert any("cast for every" in e for e in script.validate(s, _facts(), FEATURE, set(), set()))


def test_host_banter_and_nonverbals():
    s = _set_shot(_script(), say="[S1] Wow. (clears throat) That is bad. [S2] (laughs) Indeed.",
                  cast={"S1": "anchor", "S2": "coanchor"})
    assert not any("S1" in e or "S2" in e or "parenthetical" in e
                   for e in script.validate(s, _facts(), FEATURE, set(), set()))
    s = _set_shot(_script(), say="Markets fell (pause for effect) sharply.")
    assert any("forbidden parenthetical" in e
               for e in script.validate(s, _facts(), FEATURE, set(), set()))


def test_speech_helpers():
    from morning_brief import speech
    t = "[S1] Wow. (clears throat) Bad. [S2] Do not ignore this."
    assert speech.turns(t) == [("S1", "Wow. (clears throat) Bad."), ("S2", "Do not ignore this.")]
    assert speech.plain(t) == "Wow. Bad. Do not ignore this."
    shot = {"say": t, "cast": {"S1": "anchor", "S2": "guest_male"},
            "cast_names": {"S1": "Anchor", "S2": "Matthew Prince"}}
    assert speech.readable(shot) == "Anchor: Wow. Bad. / Matthew Prince: Do not ignore this."


def test_quote_photo_must_be_captioned_person():
    feat = dict(FEATURE, images=[{"url": "u", "caption": "Matthew Prince, Cloudflare CEO"},
                                 {"url": "v", "caption": "Chrome logo"}])
    base = dict(say="Do not ignore this.", speaker="guest_male", quote_of="Matthew Prince, CEO")
    ok = _set_shot(_script(), visual={"type": "feature_image", "index": 0}, **base)
    assert not any("captioned" in e or "news photo" in e
                   for e in script.validate(ok, _facts(), feat, set(), {"n1"}))
    wrong = _set_shot(_script(), visual={"type": "feature_image", "index": 1}, **base)
    assert any("not captioned" in e for e in script.validate(wrong, _facts(), feat, set(), {"n1"}))
    news = _set_shot(_script(), visual={"type": "photo", "news_id": "n1"}, **base)
    assert any("news photo" in e for e in script.validate(news, _facts(), feat, set(), {"n1"}))
