from __future__ import annotations

from morning_brief import deliver


def test_text_version_splits_under_limit_and_links_sources():
    news = {"n1": {"url": "https://example.com/a"}}
    segs = [{"id": f"s{k}", "title": f"T{k}",
             "shots": [{"say": "x" * 300, "sources": ["n1"]} for _ in range(5)]} for k in range(6)]
    msgs = deliver.text_version({"segments": segs}, news, "header")
    assert all(len(m) <= deliver.LIMIT for m in msgs)
    assert "<https://example.com/a>" in "".join(msgs)
    assert msgs[0].startswith("header")
