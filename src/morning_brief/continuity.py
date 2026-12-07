"""What is new since the previous brief, and a check that the script does not repeat it.

On 2026-12-06 twelve of forty-two shots re-ran Saturday's material: the writer had never
seen Saturday's script, so it re-picked the same feature and walked the same Monero
answer again; markets read Friday's closes word for word (no trading at the weekend);
track re-read the same listings. Fresh news was not the problem (1 of 97 items overlapped).
"""

from __future__ import annotations

import difflib
import json
from pathlib import Path

from .speech import plain

# A shot this close to one of yesterday's (difflib ratio on the spoken words) is a re-run.
# Measured on 12-06 vs 12-05: re-told shots scored 0.41-0.55, fresh ones 0.29-0.40; the
# formulaic open/close are exempt.
SIMILAR = 0.5
# Markets lines are formulaic by nature ("the S and P fell about ... since the ... close"):
# 12-07's test build failed three drafts on a markets shot that only shared the template.
# Stale market data is caught by the chart check instead.
EXEMPT = {"open", "close", "markets"}
MARK = "[continuity] "


def previous(out_root: Path, date: str) -> dict | None:
    days = sorted(d for d in out_root.glob("????-??-??")
                  if d.name < date and (d / "script.json").exists() and (d / "facts.json").exists())
    if not days:
        return None
    d = days[-1]
    return {"date": d.name, "script": json.loads((d / "script.json").read_text()),
            "facts": json.loads((d / "facts.json").read_text())}


def _urls(shot: dict, news_by_id: dict) -> set[str]:
    out = set()
    for s in shot.get("sources") or []:
        if s in news_by_id:
            out.add(news_by_id[s]["url"])
        elif isinstance(s, str) and s.startswith("http"):
            out.add(s)
    return out


def summarize(facts: dict, prev: dict | None) -> dict | None:
    """The 'since yesterday' block the writer sees, and the validator enforces."""
    if not prev:
        return None
    pf = prev["facts"]
    p_news = {i["id"]: i for i in pf["news"]["items"]}
    said = []
    for seg in prev["script"].get("segments", []):
        for sh in seg.get("shots", []):
            said.append({"segment": seg.get("id"), "say": plain(sh.get("say", "")),
                         "urls": sorted(_urls(sh, p_news))})
    p_asof = {q["symbol"]: q.get("as_of") for q in pf["markets"]["quotes"]}
    fresh_quotes = [q["symbol"] for q in facts["markets"]["quotes"]
                    if q.get("as_of") and q.get("as_of") != p_asof.get(q["symbol"])]
    # Track re-ingests listings under new ids, and RSD prices drift with the exchange rate
    # (2,267 -> 2,264.57 for the same board on 12-05/06), so identity is the URL and only a
    # price move over 3% counts as a change.
    p_price = {li.get("url"): li.get("price") for li in pf["track"].get("listings", [])}

    def changed(li: dict) -> bool:
        old = p_price.get(li.get("url"))
        if li.get("url") not in p_price:
            return True
        return bool(old and li.get("price") and abs(li["price"] - old) / old > 0.03)

    new_listings = [li["id"] for li in facts["track"].get("listings", []) if changed(li)]
    feature_seg = next((s for s in prev["script"].get("segments", []) if s.get("id") == "feature"), {})
    return {
        "previous_date": prev["date"],
        "previous_feature": " ".join(plain(sh.get("say", "")) for sh in feature_seg.get("shots", []))[:1500],
        "said_yesterday": said,
        "markets_with_new_data": fresh_quotes,
        "new_or_changed_listings": new_listings,
    }


def check(script: dict, since: dict | None, facts: dict, feature: dict | None) -> list[str]:
    if not since:
        return []
    errs: list[str] = []
    news_by_id = {i["id"]: i for i in facts["news"]["items"]}
    curated = {f["source"] for f in (feature or {}).get("facts", []) + (feature or {}).get("serbia_facts", [])}
    old_urls = {u for s in since["said_yesterday"] for u in s["urls"]} - curated
    old_says = [s["say"] for s in since["said_yesterday"]]
    fresh_q = set(since["markets_with_new_data"])
    new_l = set(since["new_or_changed_listings"])
    for seg in script.get("segments", []):
        sid = seg.get("id")
        shots = seg.get("shots") or []
        for k, sh in enumerate(shots):
            where = f"{sid}[{k}]"
            if sid not in EXEMPT:
                say = plain(sh.get("say", ""))
                best = max((difflib.SequenceMatcher(None, say, o).ratio() for o in old_says), default=0)
                if best > SIMILAR:
                    errs.append(MARK + f"{where}: repeats yesterday's brief (similarity {best:.2f}); "
                                "say only what is new, or drop the shot")
                reused = _urls(sh, news_by_id) & old_urls
                if reused:
                    errs.append(MARK + f"{where}: cites a story already reported yesterday ({sorted(reused)[0]})")
            v = sh.get("visual") or {}
            if sid == "markets" and v.get("type") == "chart" and v.get("id") not in fresh_q:
                errs.append(MARK + f"{where}: chart {v.get('id')} has no new data since yesterday")
            if sid == "track" and v.get("type") == "listing" and v.get("id") not in new_l:
                errs.append(MARK + f"{where}: listing {v.get('id')} was already shown yesterday")
        if sid == "markets" and not fresh_q and len(shots) > 1:
            errs.append(MARK + "markets: no new market data since yesterday; one short shot only")
        if sid == "track" and not new_l and len(shots) > 1:
            errs.append(MARK + "track: no new or changed listings; one short shot only")
    return errs


def prune(script: dict, errs: list[str]) -> list[str]:
    """Last resort after the writer's final draft: drop the shots that only fail continuity,
    keeping at least one shot per segment, so a near-miss repeat costs a shot, not the brief."""
    import re

    drop: dict[str, set[int]] = {}
    for e in errs:
        m = re.match(re.escape(MARK) + r"(\w+)\[(\d+)\]", e)
        if m:
            drop.setdefault(m.group(1), set()).add(int(m.group(2)))
    done = []
    for seg in script.get("segments", []):
        bad = drop.get(seg.get("id"), set())
        shots = seg.get("shots") or []
        keep = [sh for k, sh in enumerate(shots) if k not in bad]
        if bad and keep:
            seg["shots"] = keep
            done.append(f"{seg['id']}: dropped {len(shots) - len(keep)}")
    return done
