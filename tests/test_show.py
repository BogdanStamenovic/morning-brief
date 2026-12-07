from morning_brief import continuity, show


def _facts(sections):
    items = [{"id": f"n{k}", "section": s, "url": f"https://x/{s}/{k}"}
             for k, s in enumerate(sections)]
    return {"news": {"items": items}, "agents": [{"name": "a"}],
            "markets": {"quotes": []}, "track": {"listings": []}}


ALL = ["robotics", "security", "brain", "bio", "design", "builder", "tech", "economy"] * 3


def test_plan_spine_and_three_desks():
    p = show.plan("2026-12-08", _facts(ALL + ["serbia", "world"]), None, {}, False)
    ids = [s["id"] for s in p]
    assert ids[:3] == ["open", "agents", "headlines"] and ids[-1] == "close"
    desks = [i for i in ids if i in show.DESKS]
    assert len(desks) == 3


def test_yesterdays_desks_sit_out_and_thin_desks_skip():
    hist = {"2026-12-07": {"desks": ["robotlab", "redteam", "brain"], "formats": {}}}
    facts = _facts(ALL + ["design"])
    p = show.plan("2026-12-08", facts, None, hist, False)
    desks = {s["id"] for s in p if s["id"] in show.DESKS}
    assert not desks & {"robotlab", "redteam", "brain"}
    thin = _facts(["robotics", "security", "security"])
    p = show.plan("2026-12-08", thin, None, {}, False)
    assert [s["id"] for s in p if s["id"] in show.DESKS] == ["redteam"]


def test_stale_markets_and_track_are_dropped():
    since = {"said_yesterday": [], "markets_with_new_data": [], "new_or_changed_listings": []}
    ids = [s["id"] for s in show.plan("2026-12-08", _facts(ALL), since, {}, True)]
    assert "markets" not in ids and "track" not in ids and "feature" in ids


def test_repeat_of_yesterday_is_rejected():
    said = "the quick brown fox jumped over the lazy dog near the river bank today"
    since = {"said_yesterday": [{"segment": "tech", "say": said, "urls": ["https://x/old"]}],
             "markets_with_new_data": ["BTC-USD"], "new_or_changed_listings": [1]}
    facts = {"news": {"items": [{"id": "n1", "url": "https://x/old"}, {"id": "n2", "url": "https://x/new"}]}}
    scr = {"segments": [{"id": "tech", "shots": [
        {"say": said, "sources": ["n2"]},
        {"say": "something else entirely about a new chip launch", "sources": ["n1"]},
        {"say": "a completely different and fresh story", "sources": ["n2"]}]}]}
    errs = continuity.check(scr, since, facts, None)
    assert any("tech[0]: repeats" in e for e in errs)
    assert any("tech[1]: cites a story already reported" in e for e in errs)
    assert not any("tech[2]" in e for e in errs)
