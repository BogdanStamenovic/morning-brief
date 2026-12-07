"""Today's running order: a short fixed spine plus desks that rotate day to day.

Bogdan on the 2026-12-06 brief: "the feel is repetitive, all the same segments". Ten
fixed segments in a fixed order, all general news, read the same every morning. Now
the spine stays (open, his agents, the headlines, close). The rest is two to three
desks picked from a pool weighted by his interests. A desk that ran yesterday sits
out today. A desk without enough fresh material is skipped. Each desk gets a
storytelling format that also rotates.
"""

from __future__ import annotations

import random
from datetime import datetime

# id -> title, accent colour, news sections it draws on, what the writer should do with it,
# and a base weight (how much it matches his interests: life-map interests.md, 2026-12-07).
DESKS: dict[str, dict] = {
    "robotlab": {"title": "ROBOT LAB", "accent": "#00b4d8", "sections": ["robotics"], "weight": 1.0,
                 "guide": "robotics, SLAM, computer vision, autonomy. Explain the mechanism the way a "
                          "student building a competition robot would want it: what it does, how, and "
                          "the one idea worth stealing."},
    "redteam": {"title": "RED TEAM", "accent": "#e63946", "sections": ["security"], "weight": 1.0,
                "guide": "the security story of the day: what broke, how the attack works, who is "
                         "exposed, what to patch. Concrete, technical, no fear-mongering."},
    "brain": {"title": "BRAIN & SLEEP", "accent": "#9b5de5", "sections": ["brain"], "weight": 0.9,
              "guide": "neuroscience, sleep and dream research, the mind. Say what was measured and "
                       "how big the study was; flag mouse-only or tiny studies."},
    "labbench": {"title": "LAB BENCH", "accent": "#2a9d8f", "sections": ["bio"], "weight": 0.7,
                 "guide": "biology and genetics results. What was found, how, and why it matters."},
    "design": {"title": "DESIGN DESK", "accent": "#f4a261", "sections": ["design"], "weight": 0.6,
               "guide": "one or two well-designed objects, buildings or products and WHY the design "
                        "works: form, material, the decision behind it."},
    "builder": {"title": "BUILDER'S CORNER", "accent": "#ffb703", "sections": ["builder"], "weight": 0.8,
                "guide": "maker and hardware projects worth stealing ideas from: what was built, the "
                         "clever trick, what it cost or needed."},
    "tech": {"title": "TECH", "accent": "#4cc9f0", "sections": ["tech"], "weight": 0.9,
             "guide": "the two or three biggest technology stories, AI first."},
    "economy": {"title": "ECONOMY", "accent": "#90be6d", "sections": ["economy"], "weight": 0.5,
                "guide": "the one or two economic stories that matter, in plain terms."},
}
FORMATS = {
    "explainer": "a clear explainer: what happened, how it works, why it matters",
    "interview": "an interview: the host sets up, a guest voice reads REAL verbatim quotes from "
                 "the facts (dialogue shot with quote_of); if there are no usable quotes, use an explainer",
    "numbers": "'three numbers': each shot built around one striking number from the facts, on a card",
    "rapid": "rapid fire: four to six one-sentence items, a card or photo each",
}
PER_DAY = 3
MIN_ITEMS = 2


def plan(date: str, facts: dict, since: dict | None, history: dict, has_feature: bool) -> list[dict]:
    """The running order. `history` is {date: {"desks": [...], "formats": {...}}}."""
    by_section: dict[str, int] = {}
    old_urls = {u for s in (since or {}).get("said_yesterday", []) for u in s["urls"]}
    for i in facts["news"]["items"]:
        if i["url"] not in old_urls:
            by_section[i["section"]] = by_section.get(i["section"], 0) + 1
    past = sorted(d for d in history if d < date)
    yesterday = set(history[past[-1]]["desks"]) if past else set()

    def days_since(desk: str) -> int:
        for k, d in enumerate(reversed(past)):
            if desk in history[d]["desks"]:
                return k + 1
        return 30

    rnd = random.Random(date)
    cands = []
    for did, d in DESKS.items():
        n = sum(by_section.get(s, 0) for s in d["sections"])
        if n < MIN_ITEMS or did in yesterday:
            continue
        # Interest weight times staleness, plus a little date-seeded noise so ties break
        # differently on different days.
        cands.append((d["weight"] * min(days_since(did), 7) + rnd.random() * 0.5, did))
    cands.sort(reverse=True)
    weekday = datetime.strptime(date, "%Y-%m-%d").weekday()
    picked = [d for _, d in cands[:PER_DAY + (1 if weekday == 6 else 0)]]
    rnd.shuffle(picked)

    last_fmt = history[past[-1]].get("formats", {}) if past else {}
    fmts = list(FORMATS)
    rnd.shuffle(fmts)
    used: set[str] = set()
    segs: list[dict] = [{"id": "open", "title": "GOOD MORNING", "guide": OPEN}]
    if facts.get("agents"):
        segs.append({"id": "agents", "title": "YOUR AGENTS", "guide": AGENTS})
    if has_feature:
        segs.append({"id": "feature", "title": "FEATURED", "guide": FEATURE, "accent": "#d4a017"})
    segs.append({"id": "headlines", "title": "THE HEADLINES", "guide": HEADLINES})
    for did in picked:
        f = next((x for x in fmts if x not in used and x != last_fmt.get(did)), "explainer")
        used.add(f)
        d = DESKS[did]
        segs.append({"id": did, "title": d["title"], "accent": d["accent"], "sections": d["sections"],
                     "format": f, "guide": f"{d['guide']} Format today: {FORMATS[f]}."})
    if since is None or since.get("markets_with_new_data"):
        segs.append({"id": "markets", "title": "MARKETS", "guide": MARKETS})
    if since is None or since.get("new_or_changed_listings"):
        segs.append({"id": "track", "title": "THE DEAL HUNT", "guide": TRACK})
    segs.append({"id": "close", "title": "THAT'S THE BRIEF", "guide": "one or two lines; a "
                 "personal, warm sign-off that refers to something in today's show."})
    return segs


def record(history: dict, date: str, segs: list[dict]) -> dict:
    history = dict(history)
    history[date] = {"desks": [s["id"] for s in segs if s["id"] in DESKS],
                     "formats": {s["id"]: s["format"] for s in segs if s.get("format")}}
    for d in sorted(history)[:-14]:
        del history[d]
    return history


def sections_for(segs: list[dict]) -> set[str]:
    out = {"serbia", "world"}
    for s in segs:
        out.update(s.get("sections", []))
    return out


OPEN = ("greet him by name, the date, then the three things worth his attention today "
        "(one sentence each). Vary the greeting; never the same opening line two days running.")
AGENTS = ("what his agents ACHIEVED since the last brief, and what needs HIM today (decisions, "
          "deadlines, blockers) first. Skip noise and anything said yesterday. Name agents by name. "
          "Visual type \"agents\" with up to 6 rows of {\"name\",\"line\"} (line <= 70 chars). "
          "Nothing new: one shot saying so.")
FEATURE = ("the featured story from the feature file, as an explainer in time order, ending with "
           "what it means for Bogdan. Use feature_image visuals and charts.")
HEADLINES = ("the biggest Serbian and world politics stories since yesterday, three to five shots, "
             "Serbia first. Translate Serbian headlines to English.")
MARKETS = ("only quotes in since_yesterday.markets_with_new_data (all of them on a first brief). "
           "The board, then the one or two notable movers with a chart. State the reference date "
           "given in change_since for every move.")
TRACK = ("the deal-hunter listings that are new or changed (since_yesterday.new_or_changed_listings). "
         "page_state \"unknown\" means stock NOT verified; say so. Visual \"listing\" with a listing id.")
