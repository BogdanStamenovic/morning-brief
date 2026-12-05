"""Real photos, charts and the HTML-rendered frames of the show.

Photos are always the publisher's own lead image (og:image) of the article being
discussed; nothing is generated to look like news photography.
"""

from __future__ import annotations

import html
import io
import json
import re
import subprocess
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

from PIL import Image

from .gather import http_get

Log = Callable[[str], None]
W, H = 1920, 1080
MIN_WIDTH = 600

_OG = [re.compile(p, re.I) for p in (
    r'<meta[^>]+property=["\']og:image(?::url)?["\'][^>]+content=["\']([^"\']+)',
    r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:image(?::url)?["\']',
    r'<meta[^>]+name=["\']twitter:image["\'][^>]+content=["\']([^"\']+)',
)]


def og_image(page_url: str) -> str | None:
    try:
        text = http_get(page_url, timeout=12).decode("utf-8", "ignore")
    except Exception:  # noqa: BLE001
        return None
    for rx in _OG:
        m = rx.search(text)
        if m:
            return html.unescape(m.group(1))
    return None


def download_image(url: str, dest: Path) -> bool:
    try:
        data = http_get(url, timeout=15)
        img = Image.open(io.BytesIO(data))
        img.load()
    except Exception:  # noqa: BLE001
        return False
    if img.width < MIN_WIDTH:
        return False
    img.convert("RGB").save(dest, "JPEG", quality=90)
    return True


def fetch_news_images(items: list[dict], outdir: Path, log: Log) -> dict[str, str]:
    """Return {news_id: local jpg path} for items whose lead photo is usable."""
    outdir.mkdir(parents=True, exist_ok=True)

    def one(item: dict) -> tuple[str, str | None]:
        dest = outdir / f"{item['id']}.jpg"
        if dest.exists():
            return item["id"], str(dest)
        # The RSS thumbnail is usually 240 px; the article's og:image is the full one.
        for cand in (og_image(item["url"]), item.get("feed_image")):
            if cand and download_image(cand, dest):
                return item["id"], str(dest)
        return item["id"], None

    with ThreadPoolExecutor(12) as ex:
        res = dict(r for r in ex.map(one, items) if r[1])
    log(f"images: {len(res)}/{len(items)} news items have a usable lead photo")
    return res


def fetch_feature_images(feature: dict | None, outdir: Path, log: Log) -> list[str | None]:
    if not feature:
        return []
    outdir.mkdir(parents=True, exist_ok=True)
    out: list[str | None] = []
    for k, im in enumerate(feature.get("images", [])):
        dest = outdir / f"feature{k}.jpg"
        ok = dest.exists() or download_image(im["url"], dest)
        if not ok and im.get("page"):
            cand = og_image(im["page"])
            ok = bool(cand) and download_image(cand, dest)
        out.append(str(dest) if ok else None)
    log(f"images: {sum(1 for x in out if x)}/{len(out)} feature photos")
    return out


# ---------------------------------------------------------------- charts

BG, FG, MUTED, UP, DOWN, ACCENT = "#0b1020", "#f2f4f8", "#8a93a8", "#2fbf71", "#e5484d", "#4ea1ff"


def make_charts(quotes: list[dict], outdir: Path, log: Log) -> dict[str, str]:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.dates as mdates
    import matplotlib.pyplot as plt
    from matplotlib import font_manager

    for f in FONTS.glob("*.ttf"):
        font_manager.fontManager.addfont(str(f))
    plt.rcParams["font.family"] = "Inter"

    outdir.mkdir(parents=True, exist_ok=True)
    res: dict[str, str] = {}
    for q in quotes:
        if len(q["series"]) < 3:
            continue
        xs = [datetime.fromtimestamp(t, timezone.utc) for t, _ in q["series"]]
        ys = [c for _, c in q["series"]]
        color = UP if ys[-1] >= ys[0] else DOWN
        fig = plt.figure(figsize=(W / 100, H / 100), dpi=100, facecolor=BG)
        ax = fig.add_axes((0.07, 0.2, 0.86, 0.55), facecolor=BG)
        ax.plot(xs, ys, color=color, lw=5, solid_capstyle="round")
        ax.fill_between(xs, ys, min(ys), color=color, alpha=0.12)
        ax.scatter([xs[-1]], [ys[-1]], s=220, color=color, zorder=5)
        for sp in ax.spines.values():
            sp.set_visible(False)
        ax.tick_params(colors=MUTED, labelsize=20, length=0)
        ax.grid(axis="y", color="#1e2740", lw=1.5)
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %-d"))
        ax.xaxis.set_major_locator(mdates.WeekdayLocator(byweekday=0))
        fmt = "{:,.4f}" if ys[-1] < 10 else "{:,.2f}" if ys[-1] < 1000 else "{:,.0f}"
        cur = q.get("currency") or ""
        fig.text(0.07, 0.86, q["label"], color=FG, fontsize=54, weight="bold")
        fig.text(0.07, 0.80, f"{fmt.format(ys[-1])} {cur}   ·   1 month", color=MUTED,
                 fontsize=26)
        if q.get("change_pct") is not None:
            ch = q["change_pct"]
            fig.text(0.93, 0.86, f"{ch:+.1f}%", color=UP if ch >= 0 else DOWN, fontsize=60,
                     weight="bold", ha="right")
            fig.text(0.93, 0.80, f"since {q.get('change_since')} close", color=MUTED,
                     fontsize=22, ha="right")
        fig.text(0.07, 0.08, f"Source: Yahoo Finance · as of {q['as_of'].replace('T', ' ')} UTC",
                 color=MUTED, fontsize=18)
        path = outdir / f"chart_{re.sub(r'[^A-Za-z0-9]+', '_', q['symbol'])}.png"
        fig.savefig(path, facecolor=BG)
        plt.close(fig)
        res[q["symbol"]] = str(path)
    log(f"charts: {len(res)} rendered")
    return res


# ---------------------------------------------------------------- HTML frames

TEMPLATES = Path(__file__).parent / "templates"
FONTS = Path(__file__).parent / "assets" / "fonts"


def render_html(html_text: str, dest: Path, transparent: bool = False) -> None:
    src = dest.with_suffix(".html")
    src.write_text(html_text)
    cmd = ["google-chrome-stable", "--headless=new", "--disable-gpu", "--hide-scrollbars",
           "--no-first-run", "--allow-file-access-from-files",
           f"--window-size={W},{H}", f"--screenshot={dest}"]
    if transparent:
        cmd.append("--default-background-color=00000000")
    cmd.append(src.as_uri())
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    if r.returncode != 0 or not dest.exists():
        raise RuntimeError(f"chrome screenshot failed for {dest.name}: {r.stderr[-300:]}")


def page(body: str, css_extra: str = "") -> str:
    css = (TEMPLATES / "style.css").read_text().replace("FONTS_DIR", FONTS.as_uri())
    return (f"<!doctype html><html><head><meta charset='utf-8'><style>{css}{css_extra}"
            f"</style></head><body>{body}</body></html>")


def esc(s: object) -> str:
    return html.escape(str(s))


def dump(path: Path, obj: object) -> None:
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=1, default=str))
