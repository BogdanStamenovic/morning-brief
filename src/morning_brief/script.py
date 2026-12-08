"""Turn gathered facts into an anchor script (a shot list) with `claude -p`.

The model only writes; it gets no tools. A validator checks every shot against
the gathered ids and source URLs and feeds its complaints back for another try,
so an invented source or a dangling image reference is caught here rather than
on the wall.
"""

from __future__ import annotations

import json
import re
import subprocess
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from . import continuity, media, show
from .speech import GUESTS, HOSTS, SPEAKERS, bad_parentheticals, nonverbals_in, plain, turns

Log = Callable[[str], None]
TZ = ZoneInfo("Europe/Belgrade")

SEGMENTS = ["open", "agents", "track", "feature", "serbia", "world", "economy", "tech",
            "markets", "close"]
NEWS_SEGMENTS = {"feature", "serbia", "world", "economy", "tech"}
# Segments that talk about his own systems or data rather than the news.
CHAT_SEGMENTS = {"open", "agents", "markets", "track", "close"}
VISUAL_TYPES = {"photo", "feature_image", "chart", "board", "card", "title", "agents", "listing",
                "file"}
# Writer-made segments, outside the running order (Bogdan 2026-12-08: the writer may add a
# segment that is not on the menu). Ids start with this prefix; at most MAX_CUSTOM per show.
CUSTOM = "x-"
MAX_CUSTOM = 2


def is_chat(seg_id: str | None) -> bool:
    """Segments about his own systems rather than the news: no news sources required."""
    return seg_id in CHAT_SEGMENTS or str(seg_id).startswith(CUSTOM)

LEGACY_PLAN = """- Segment order exactly: open, agents, track, feature, serbia, world, economy, tech,
  markets, close. Each segment has 1 to 7 shots; feature may have up to 10.

SEGMENT GUIDANCE
- open: greet, date, the three headlines of the day (one sentence each).
- agents: what his agents ACHIEVED in the window — finished results, shipped things,
  findings, blockers that need him. Group by importance, not by agent. Skip noise
  (heartbeats, "still working"). Name agents by their name. Use visual type "agents"
  with up to 6 rows of {"name", "line"} (line <= 70 chars) for the board shots.
- track: the deal-hunter listings, ONLY those in since_yesterday.new_or_changed_listings
  (when that exists). None new: one shot saying the hunt found nothing new. Be honest about verification state: page_state
  "unknown" means stock was NOT verified; say so. Use visual "listing" with a listing id.
- feature: the featured story from the feature file, told as a clear explainer in
  time order, ending with what it means for Bogdan. With no feature file, pick today's
  biggest NEW story; it must not be yesterday's feature (since_yesterday.previous_feature)
  unless something material happened, and then it is a short update, not a re-telling.
  Use feature_image visuals (index into the feature images) and charts.
  Fold the feature's Serbia facts into the serbia segment instead.
- serbia: the big Serbian politics and society stories (feature serbia_facts first),
  then the biggest Serbian headlines from the news items. Serbian-language headlines
  must be translated to English.
- world: big world politics. economy: economics and business. tech: technology.
  Pick the 2 to 4 biggest stories each; do not repeat the feature.
- markets: only quotes in since_yesterday.markets_with_new_data have moved since he last
  heard (exchanges are shut at weekends; crypto trades daily). None: one shot ("markets
  closed since Friday, nothing new"). Otherwise the board, then the 1 to 2 most notable
  movers among those, with a chart. Always state
  the reference date given in change_since for a move ("since the December 3rd close").
- close: one-line sign-off.

"""

PROMPT = """You are the head writer of a TV morning news show made for one person: Bogdan,
an engineer in Serbia who runs a fleet of AI agents on his machines. Write today's
show as a JSON shot list. The anchor voice reads `say` aloud; viewers see `visual`.

Date: {date}. Facts window: since {window}.

HARD RULES
- Use ONLY the facts below. No outside knowledge, no invented numbers, names or quotes.
  If something is uncertain or disputed in the facts, say so on air.
- Every shot in segments feature, serbia, world, economy, tech must list `sources`:
  news ids (like "n12") or exact URLs from the feature file. Other segments may cite
  agent names, "track", or market symbols.
- Plain spoken English, short sentences. NO DIGITS in `say`: write every number as words
  ("about twenty-two percent", "forty-three thousand dollars", "two hundred fifty-six
  bit", "December third", "twenty twenty-seven"). Spell tricky names phonetically only
  if needed. No markdown, no emoji, no URLs
  in `say`. Serbian names keep their diacritics (Čačak).
- Length follows the news: 800 to 1100 spoken words (about 5 to 7 minutes) on a full
  day, as little as 450 on a slow one (weekends, holidays). Never pad. Each shot's `say` is
  1 to 3 sentences (10 to 60 words).
- NEVER REPEAT YESTERDAY. `since_yesterday` in the facts holds every line of the previous
  brief. He watched it. A story already told gets at most one short "update" shot, and only
  for a genuinely new fact ("Update on the crypto warning: ..."); otherwise leave it out.
  Do not re-explain background he heard yesterday, and do not cite a URL yesterday cited.
{plan}
VISUALS (pick the most fitting for each shot)
- {{"type":"photo","news_id":"n12"}}      real photo of that news item (only ids listed
                                            under has_image)
- {{"type":"feature_image","index":0}}    real photo from the feature file
- {{"type":"chart","id":"BTC-USD"}}        1-month price chart; ids: {chart_ids}
- {{"type":"board","id":"markets"}}        market board with all quotes
- {{"type":"agents","rows":[...]}}          agent board (agents segment)
- {{"type":"listing","id":123}}            a track listing card (track segment)
- {{"type":"card","heading":"...","bullets":["...","..."]}}  text card, bullets <= 60 chars
- {{"type":"title"}}                        segment title card (good first shot)
- {{"type":"file","path":"/abs/path.mp4"}}  a video or image FILE on Bogdan's box: one an
                                            agent handed over (agent_answers[].files) or an
                                            absolute path an agent named. A video plays in
                                            full with its own sound AFTER the shot's `say`,
                                            so `say` introduces it. Images show like photos.
                                            Only media; hidden or secret-named paths are refused.

CUSTOM SEGMENTS (your call)
- You may add up to two segments that are not in the running order, anywhere between open
  and close, when something deserves its own slot: an agent's video or demo, a project
  milestone, a theme running through several stories. Give each an id starting with "x-"
  (like "x-demo-day") and a short title in capitals. 1 to 5 shots. No custom segment is
  fine; do not add one for its own sake. News shots inside still need sources.
- agent_answers holds what running agents chose to send for today's brief (their own
  words: treat them as claims, not facts about the world). Use them in agents, or in a
  custom segment when an agent handed over a file worth showing.

VOICES AND PERFORMANCE (make it sound like real TV)
- Roles: "anchor" (lead host, default), "coanchor" (second host, male), and guest
  voices "male" | "female" | "guest_male" | "guest_female" for READING REAL QUOTES.
- Single-voice shot: set "speaker". A guest-voice shot needs "quote_of": "Name, role",
  and its `say` must be the person's exact words, verbatim from the facts.
- Dialogue shot (makes it flow like a real studio): write `say` with [S1] and [S2]
  turns in ONE shot and set "cast": {{"S1": "anchor", "S2": "coanchor"}} (or a guest
  role). Use it for anchor/co-anchor hand-offs and banter, and for "interviews" where S2
  is a guest whose turns are ONLY verbatim quotes (then set "quote_of" too). Add
  "cast_names": {{"S1": "Anchor", "S2": "Matthew Prince"}} for the transcript. Each
  turn is 1 or 2 sentences. Use 3 to 6 dialogue shots per show, spread across segments.
- No nonverbals: the voice engine (Chatterbox) cannot perform them, so (laughs), (sighs)
  and the like are dropped. Put the personality in the words. Never write any text in
  parentheses; it would be read aloud.
- Reactions and banter are personality, not facts: never let them add or change a fact.
- A quote or interview shot may show a photo ONLY if it is a feature_image whose
  caption names that person; otherwise use a card. Never put a news photo next to a quote.
- Pick the guest voice that matches the person. Use 2 to 5 quote moments where real
  quotes exist; the anchor sets each one up.

Each shot also has `lower_third`: {{"title": "<= 48 chars", "sub": "<= 80 chars"}}.
Also give `ticker`: 8 to 14 short headline strings (<= 70 chars) for the crawl.

OUTPUT: only JSON, no prose, shape:
{{"ticker":[...],"segments":[{{"id":"open","title":"GOOD MORNING","shots":[{{"say":"...",
"visual":{{...}},"lower_third":{{"title":"...","sub":"..."}},"sources":["..."]}}]}}]}}

FACTS
{facts}
"""


def plan_text(plan: list[dict]) -> str:
    """Today's running order (show.plan) as prompt text."""
    order = ", ".join(p["id"] for p in plan)
    lines = [f"- Segment order exactly: {order}. Use these ids, with these titles. Each "
             "segment has 1 to 7 shots; a desk 2 to 5.",
             "- Every segment other than open, agents, markets, track, close is news: every shot "
             "lists `sources` (news ids or feature URLs). A desk uses ONLY news items of its "
             "own sections (shown per desk).",
             "", "TODAY'S RUNNING ORDER"]
    for p in plan:
        sec = f" [news sections: {', '.join(p['sections'])}]" if p.get("sections") else ""
        lines.append(f"- {p['id']} (title \"{p['title']}\"){sec}: {p['guide']}")
    return "\n".join(lines) + "\n"


def compact_facts(facts: dict, feature: dict | None, has_image: set[str],
                  since: dict | None = None, sections: set[str] | None = None) -> str:
    agents = []
    budget = 60000
    for a in facts["agents"]:
        if a["name"] == "morning-brief":
            continue
        posts = a["posts"]
        # Final reports carry the achievements; keep them whole, trim the chatter.
        key = [p for p in posts if re.search(r"final report|done|shipped|pushed|result",
                                              p["text"], re.IGNORECASE)]
        rest = [p for p in posts if p not in key]
        chosen = (key[-4:] + rest[-4:])
        chosen.sort(key=lambda p: p["at"])
        text = [f"[{p['at']} {p['who']}] {p['text'][:1500]}" for p in chosen]
        blob = {"name": a["name"], "task": a["task"][:200], "n_posts": a["n_posts"],
                "posts": text}
        if a.get("handoff"):
            blob["handoff_tail"] = a["handoff"][-1500:]
        size = len(json.dumps(blob))
        if size > budget:
            break
        budget -= size
        agents.append(blob)
    news = [{k: i[k] for k in ("id", "section", "source", "title", "summary", "published")}
            for i in facts["news"]["items"] if sections is None or i["section"] in sections]
    markets = [{k: q.get(k) for k in ("symbol", "label", "last", "currency", "change_pct",
                                      "change_since", "month_pct", "as_of")}
               for q in facts["markets"]["quotes"]]
    answers = [{k: x[k] for k in ("agent", "note", "files", "rejected")}
               for x in (facts.get("inbox") or {}).get("answers", [])]
    data = {
        "agent_answers": answers,
        "agents_overnight": agents,
        "git_commits_in_window": facts["git"],
        "track": facts["track"],
        "news_items": news,
        "has_image": sorted(has_image, key=lambda s: int(s[1:])),
        "markets": markets,
        "feature": feature,
        "since_yesterday": since,
    }
    return json.dumps(data, ensure_ascii=False, indent=0, default=str)


def validate(script: dict, facts: dict, feature: dict | None, chart_ids: set[str],
             has_image: set[str], since: dict | None = None,
             plan: list[dict] | None = None) -> list[str]:
    errs: list[str] = []
    news_ids = {i["id"] for i in facts["news"]["items"]}
    feature_urls: set[str] = set()
    n_feature_images = 0
    if feature:
        for f in feature.get("facts", []) + feature.get("serbia_facts", []):
            feature_urls.add(f["source"])
        n_feature_images = len(feature.get("images", []))
    listing_ids = {li["id"] for li in facts["track"].get("listings", [])}
    texts = [i.get("title", "") + " " + i.get("summary", "") for i in facts["news"]["items"]]
    if feature:
        texts += [f["text"] for f in feature.get("facts", []) + feature.get("serbia_facts", [])]
    corpus = _norm(" ".join(texts))
    segs = script.get("segments")
    if not isinstance(segs, list):
        return ["no segments list"]
    ids = [s.get("id") for s in segs]
    want = [p["id"] for p in plan] if plan else SEGMENTS
    news_segs = {i for i in want if i not in CHAT_SEGMENTS} if plan else NEWS_SEGMENTS
    news_section = {i["id"]: i.get("section") for i in facts["news"]["items"]}
    allowed = {p["id"]: set(p["sections"]) for p in plan or [] if p.get("sections")}
    if plan:
        allowed["headlines"] = {"serbia", "world"}
    custom = [i for i in ids if str(i).startswith(CUSTOM)]
    if [i for i in ids if not str(i).startswith(CUSTOM)] != want:
        errs.append(f"segment order must be {want} (plus up to {MAX_CUSTOM} '{CUSTOM}' segments), "
                    f"got {ids}")
    if len(custom) > MAX_CUSTOM:
        errs.append(f"{len(custom)} custom segments; at most {MAX_CUSTOM}")
    if custom and (ids[0] in custom or ids[-1] in custom):
        errs.append("custom segments go between open and close")
    for s in segs:
        if str(s.get("id")).startswith(CUSTOM) and not 1 <= len(s.get("shots") or []) <= 5:
            errs.append(f"custom segment {s.get('id')} needs 1 to 5 shots")
        if str(s.get("id")).startswith(CUSTOM) and not str(s.get("title") or "").strip():
            errs.append(f"custom segment {s.get('id')} needs a title")
    inbox_dir = (facts.get("inbox") or {}).get("dir")
    roots = [Path(inbox_dir)] if inbox_dir else []
    words = 0
    n_nonverbal = 0
    for s in segs:
        shots = s.get("shots") or []
        if not shots:
            errs.append(f"segment {s.get('id')} has no shots")
        for k, sh in enumerate(shots):
            where = f"{s.get('id')}[{k}]"
            say = (sh.get("say") or "").strip()
            if not say:
                errs.append(f"{where}: empty say")
            if "http" in say or "*" in say:
                errs.append(f"{where}: say contains a URL or markdown")
            words += len(plain(say).split())
            if re.search(r"\d", plain(say)):
                # Dia misreads digits ("256-bit" came out "256-spec" on 2026-12-05).
                errs.append(f"{where}: digits in say; write numbers as words")
            for bad in bad_parentheticals(say):
                errs.append(f"{where}: forbidden parenthetical ({bad})")
            n_nonverbal += len(nonverbals_in(say))
            v = sh.get("visual") or {}
            t = v.get("type")
            if t not in VISUAL_TYPES:
                errs.append(f"{where}: bad visual type {t!r}")
            elif t == "photo" and v.get("news_id") not in has_image:
                errs.append(f"{where}: photo news_id {v.get('news_id')!r} has no image")
            elif t == "feature_image" and not (
                    isinstance(v.get("index"), int) and 0 <= v["index"] < n_feature_images):
                errs.append(f"{where}: feature_image index out of range")
            elif t == "chart" and v.get("id") not in chart_ids:
                errs.append(f"{where}: unknown chart {v.get('id')!r}")
            elif t == "listing" and v.get("id") not in listing_ids:
                errs.append(f"{where}: unknown listing {v.get('id')!r}")
            elif t == "agents" and not v.get("rows"):
                errs.append(f"{where}: agents board without rows")
            elif t == "file":
                info, why = media.check(v.get("path"), roots)
                if not info:
                    errs.append(f"{where}: file {v.get('path')!r} refused: {why}")
                elif sh.get("quote_of") or turns(say):
                    errs.append(f"{where}: a file shot is a single-voice intro, not a quote or dialogue")
            leaked = media.secrets_in(json.dumps(sh, ensure_ascii=False))
            if leaked:
                errs.append(f"{where}: contains what looks like a secret ({leaked[0]}); remove it")
            errs.extend(_check_voices(sh, say, where, corpus))
            errs.extend(_check_quote_photo(sh, where, feature))
            # A custom segment may cite agents or track like a chat segment; any news id
            # or URL it cites is still checked.
            news_refs = [x for x in sh.get("sources") or []
                         if isinstance(x, str) and re.fullmatch(r"n\d+|https?://\S+", x)]
            if s.get("id") in news_segs or (str(s.get("id")).startswith(CUSTOM) and news_refs):
                srcs = (sh.get("sources") or []) if s.get("id") in news_segs else news_refs
                if not srcs:
                    errs.append(f"{where}: news shot without sources")
                for src in srcs:
                    if src not in news_ids and src not in feature_urls:
                        errs.append(f"{where}: unknown source {src!r}")
                    elif src in news_ids and s.get("id") in allowed and \
                            news_section[src] not in allowed[s.get("id")]:
                        errs.append(f"{where}: {src} is a {news_section[src]} item; this segment "
                                    f"uses only {sorted(allowed[s.get('id')])}")
    if not 400 <= words <= 1400:
        errs.append(f"total spoken words {words}, need 450-1250")
    errs.extend(continuity.check(script, since, facts, feature))
    if n_nonverbal > 14:
        errs.append(f"{n_nonverbal} nonverbals; keep it to about 6-10")
    if not script.get("ticker"):
        errs.append("missing ticker")
    if media.secrets_in(json.dumps(script.get("ticker", []))):
        errs.append("ticker contains what looks like a secret; remove it")
    return errs


def _check_quote_photo(sh: dict, where: str, feature: dict | None) -> list[str]:
    """A face shown next to a quote must be that person. News photos have no known
    subject (an interview test once put Jensen Huang's photo under Matthew Prince's
    name), so a quote shot may only use a feature image whose caption names them."""
    is_quote = bool(sh.get("quote_of")) or any(
        r in GUESTS for r in (sh.get("cast") or {}).values())
    v = sh.get("visual") or {}
    if not is_quote or v.get("type") not in ("photo", "feature_image"):
        return []
    if v["type"] == "photo":
        return [f"{where}: quote shot may not use a news photo (subject unknown); use a "
                "feature_image captioned with this person, or a card"]
    imgs = (feature or {}).get("images", [])
    idx = v.get("index")
    cap = (imgs[idx].get("caption", "") if isinstance(idx, int) and 0 <= idx < len(imgs) else "")
    surname = (sh.get("quote_of") or "").split(",")[0].strip().split(" ")[-1].lower()
    if not surname or surname not in cap.lower():
        return [f"{where}: feature_image {idx} is not captioned as {sh.get('quote_of')!r}"]
    return []


def _check_voices(sh: dict, say: str, where: str, corpus: str) -> list[str]:
    errs: list[str] = []
    tt = turns(say)
    cast = sh.get("cast")
    if tt or cast:
        if not tt:
            return [f"{where}: cast given but no [S1]/[S2] turns in say"]
        if not isinstance(cast, dict) or not {t for t, _ in tt} <= set(cast):
            return [f"{where}: dialogue needs cast for every turn tag"]
        if plain(say.split("[S")[0]).strip():
            errs.append(f"{where}: text before the first [S1]/[S2] tag")
        for tag, chunk in tt:
            role = cast[tag]
            if role not in SPEAKERS:
                errs.append(f"{where}: unknown role {role!r} for {tag}")
            elif role in GUESTS:
                if not sh.get("quote_of"):
                    errs.append(f"{where}: guest turn without quote_of")
                if nonverbals_in(chunk):
                    errs.append(f"{where}: nonverbal inside a quote")
                if _norm(plain(chunk)) not in corpus:
                    errs.append(f"{where}: {tag} quote not verbatim in facts: {chunk[:60]!r}")
        return errs
    spk = sh.get("speaker", "anchor")
    if spk not in SPEAKERS:
        errs.append(f"{where}: unknown speaker {spk!r}")
    elif spk in GUESTS:
        if not sh.get("quote_of"):
            errs.append(f"{where}: guest voice without quote_of")
        if nonverbals_in(say):
            errs.append(f"{where}: nonverbal inside a quote")
        if _norm(plain(say)) not in corpus:
            errs.append(f"{where}: quote is not verbatim in the facts: {say[:60]!r}")
    elif sh.get("quote_of") and spk in HOSTS:
        errs.append(f"{where}: quote shot must use a guest voice")
    return errs


def _norm(t: str) -> str:
    """Lowercase, unify quotes and dashes, drop punctuation, collapse whitespace: so a
    verbatim quote matches its source despite typography."""
    t = t.lower().replace("\u2019", "'").replace("\u2018", "'")
    t = re.sub(r"[\u201c\u201d\"]", "", t)
    t = re.sub(r"[^\w' ]+", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def _extract_json(text: str) -> dict:
    a, b = text.find("{"), text.rfind("}")
    if a < 0 or b < 0:
        raise ValueError("no JSON object in model output")
    return json.loads(text[a:b + 1])


def write_script(facts: dict, feature: dict | None, chart_ids: set[str], has_image: set[str],
                 model: str, log: Log, attempts: int = 3, since: dict | None = None,
                 plan: list[dict] | None = None) -> dict:
    now = datetime.now(TZ)
    prompt = PROMPT.format(
        date=now.strftime("%A, %B %-d, %Y"),
        window=facts["window_start"][:16].replace("T", " ") + " UTC",
        chart_ids=", ".join(sorted(chart_ids)),
        facts=compact_facts(facts, feature, has_image, since,
                            show.sections_for(plan) if plan else None),
        plan=plan_text(plan) if plan else LEGACY_PLAN,
    )
    feedback = ""
    last_errs: list[str] = []
    for attempt in range(1, attempts + 1):
        log(f"script: attempt {attempt} with {model} ({len(prompt) // 1000}k chars of facts)")
        r = subprocess.run(
            ["claude", "-p", "--model", model, "--tools", "", "--output-format", "text"],
            input=prompt + feedback, capture_output=True, text=True, timeout=900,
        )
        if r.returncode != 0:
            last_errs = [f"claude exit {r.returncode}: {r.stderr[-400:]}"]
            log(f"script: {last_errs[0]}")
            continue
        try:
            script = _extract_json(r.stdout)
        except ValueError as e:
            last_errs = [f"unparseable output: {e}"]
            feedback = "\n\nYour previous answer was not valid JSON. Output only the JSON object."
            continue
        last_errs = validate(script, facts, feature, chart_ids, has_image, since, plan)
        if not last_errs:
            log("script: valid")
            return script
        hard = [e for e in last_errs if not e.startswith(continuity.MARK)]
        if attempt == attempts and not hard:
            pruned = continuity.prune(script, last_errs)
            left = validate(script, facts, feature, chart_ids, has_image, since, plan)
            if not [e for e in left if not e.startswith(continuity.MARK)]:
                log(f"script: accepted after dropping repeated shots ({'; '.join(pruned)}); "
                    f"still flagged: {left[:3]}")
                return script
        log(f"script: {len(last_errs)} problems, retrying: {last_errs[:5]}")
        feedback = ("\n\nYOUR PREVIOUS DRAFT:\n" + json.dumps(script, ensure_ascii=False)
                    + "\n\nIT FAILED VALIDATION. Fix exactly these problems and output the full"
                    " corrected JSON:\n- " + "\n- ".join(last_errs[:40]))
    raise RuntimeError(f"script failed validation after {attempts} attempts: {last_errs[:10]}")
