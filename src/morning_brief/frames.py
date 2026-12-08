"""Build the per-shot background and overlay PNGs from a validated script."""

from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .visuals import esc, page, render_html

Log = Callable[[str], None]


def _fmt_price(v: float | None) -> str:
    if v is None:
        return "?"
    return f"{v:,.4f}" if v < 10 else f"{v:,.2f}" if v < 1000 else f"{v:,.0f}"


def background_html(shot: dict, seg: dict, ctx: dict) -> tuple[str, bool]:
    """Return (html, ken_burns) for the shot's background."""
    v = shot["visual"]
    t = v["type"]
    if t in ("photo", "feature_image", "file"):
        # The fallback renderer cannot play a video file; it shows images only.
        if t == "file":
            path = v.get("path") if Path(v.get("path") or "").suffix.lower() in (
                ".png", ".jpg", ".jpeg", ".webp", ".gif") else None
        else:
            path = (ctx["news_images"].get(v.get("news_id")) if t == "photo"
                    else ctx["feature_images"][v["index"]])
        if path:
            uri = Path(path).resolve().as_uri()
            body = (f"<div class='photo-blur' style=\"background-image:url('{uri}')\"></div>"
                    f"<div class='photo-fit' style=\"background-image:url('{uri}')\"></div>"
                    f"<div class='vignette'></div>")
            return page(body), True
        t = "title"
    if t == "chart":
        uri = Path(ctx["charts"][v["id"]]).resolve().as_uri()
        return page(f"<div class='photo' style=\"background-image:url('{uri}')\"></div>"), False
    if t == "board":
        rows = []
        for q in ctx["quotes"]:
            ch = q.get("change_pct")
            cls = "up" if (ch or 0) >= 0 else "down"
            chs = f"{ch:+.2f}%" if ch is not None else "-"
            rows.append(f"<tr><td class='l'>{esc(q['label'])}</td>"
                        f"<td class='v'>{_fmt_price(q['last'])} {esc(q.get('currency') or '')}</td>"
                        f"<td class='c {cls}'>{chs}</td></tr>")
        since = ctx["quotes"][0].get("change_since") if ctx["quotes"] else ""
        body = ("<div class='studio'></div><div class='grid'></div><div class='content' style='top:130px'>"
                "<div class='kicker'>Markets</div><table class='board'>" + "".join(rows) +
                f"</table><div class='note'>Change since the {esc(since)} close for each instrument; "
                "crypto trades around the clock. Source: Yahoo Finance.</div></div>")
        return page(body), False
    if t == "agents":
        cards = "".join(
            f"<div class='agent'><div class='n'>{esc(r.get('name', ''))}</div>"
            f"<div class='t'>{esc(r.get('line', ''))}</div></div>" for r in v.get("rows", [])[:6])
        body = (f"<div class='studio'></div><div class='grid'></div><div class='content' style='top:130px'>"
                f"<div class='kicker'>Overnight · your agents</div><div class='agents'>{cards}</div></div>")
        return page(body), False
    if t == "listing":
        li = ctx["listings"][v["id"]]
        img = ctx["listing_images"].get(v["id"])
        imgdiv = (f"<div class='img' style=\"background-image:url('{Path(img).resolve().as_uri()}')\"></div>"
                  if img else "")
        state = li.get("page_state") or "unknown"
        badge = ("<span class='badge ok'>stock verified</span>" if state == "in_stock"
                 else f"<span class='badge warn'>stock {esc(state)}</span>")
        price = f"{_fmt_price(li.get('price'))} {esc(li.get('currency') or '')}"
        body = (f"<div class='studio'></div><div class='content' style='top:170px'>"
                f"<div class='kicker'>Track · best finds</div><div class='listing' style='margin-top:30px'>"
                f"{imgdiv}<div><div class='price'>{price}</div><div class='title'>{esc(li['title'][:110])}</div>"
                f"{badge}<span class='badge info'>{esc(li.get('source', ''))}</span></div></div></div>")
        return page(body), False
    if t == "card":
        lis = "".join(f"<li>{esc(b)}</li>" for b in v.get("bullets", [])[:5])
        body = (f"<div class='studio'></div><div class='grid'></div><div class='content'>"
                f"<div class='kicker'>{esc(seg['title'])}</div><h2 class='card'>{esc(v.get('heading', ''))}</h2>"
                f"<ul class='bullets'>{lis}</ul></div>")
        return page(body), False
    # title
    body = (f"<div class='studio'></div><div class='grid'></div><div class='content' style='top:300px'>"
            f"<div class='kicker'>Morning Brief</div><h1 class='big'>{esc(seg['title'])}</h1>"
            f"<div class='date-line'>{esc(ctx['date_line'])}</div></div>")
    return page(body), True


def overlay_html(shot: dict, seg: dict, ctx: dict) -> str:
    v = shot["visual"]
    parts = [f"<div class='bug'><div class='b1'>MORNING BRIEF</div><div class='b2'>{esc(ctx['bug_date'])}</div></div>"]
    if v["type"] != "title":
        l3 = shot.get("lower_third") or {}
        parts.append(
            f"<div class='l3'><div class='tag'>{esc(seg['title'])}</div><div class='bar'>"
            f"<div class='t'>{esc(l3.get('title', ''))}</div><div class='s'>{esc(l3.get('sub', ''))}</div>"
            f"</div></div>")
    if shot.get("quote_of"):
        parts.append("<div class='credit' style='bottom:220px'>Quote read by AI voice</div>")
    credit = None
    if v["type"] == "photo":
        credit = ctx["news_by_id"].get(v.get("news_id"), {}).get("source")
    elif v["type"] == "feature_image":
        credit = ctx["feature"]["images"][v["index"]].get("credit")
    if credit:
        parts.append(f"<div class='credit'>Photo: {esc(credit)}</div>")
    parts.append("<div class='tickerband'></div>")
    return page("".join(parts)).replace("<body>", "<body class='overlay'>")


def ticker_label_html() -> str:
    body = ("<div style='position:absolute;left:0;top:0;width:210px;height:64px;background:#d7263d;"
            "font-family:Oswald;font-weight:700;font-size:32px;letter-spacing:3px;display:flex;"
            "align-items:center;justify-content:center;color:#fff'>LATEST</div>")
    return page(body).replace("<body>", "<body class='overlay'>")


def build_frames(script: dict, ctx: dict, outdir: Path, log: Log) -> list[dict]:
    """Render every shot's background and overlay; return a flat list of shot jobs."""
    outdir.mkdir(parents=True, exist_ok=True)
    jobs = []
    for si, seg in enumerate(script["segments"]):
        for k, shot in enumerate(seg["shots"]):
            sid = f"s{si:02d}_{k:02d}"
            bg_html, kb = background_html(shot, seg, ctx)
            jobs.append({"id": sid, "seg": seg["id"], "seg_index": si, "shot_index": k,
                         "bg": outdir / f"{sid}_bg.png", "ov": outdir / f"{sid}_ov.png",
                         "bg_html": bg_html, "ov_html": overlay_html(shot, seg, ctx),
                         "ken_burns": kb, "say": shot["say"],
                         "speaker": shot.get("speaker", "anchor"), "quote_of": shot.get("quote_of"),
                         "cast": shot.get("cast")})

    def work(j: dict) -> None:
        render_html(j["bg_html"], j["bg"])
        render_html(j["ov_html"], j["ov"], transparent=True)

    with ThreadPoolExecutor(4) as ex:
        list(ex.map(work, jobs))
    render_html(ticker_label_html(), outdir / "ticker_label.png", transparent=True)
    log(f"frames: {len(jobs)} shots rendered")
    return jobs
