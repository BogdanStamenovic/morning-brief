"""Paths and settings. Identity lives here; mechanism lives in the other modules.

Settings come from ~/.config/morning-brief/config.json (all keys optional) layered
over DEFAULTS, so a fresh install works with no config at all.
"""

from __future__ import annotations

import json
import os
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

HOME = Path.home()
CONFIG_PATH = HOME / ".config" / "morning-brief" / "config.json"
DATA_DIR = HOME / ".local" / "share" / "morning-brief"

USER_AGENT = "morning-brief/0.1 (+https://github.com/BogdanStamenovic/morning-brief)"

FEEDS: dict[str, list[tuple[str, str]]] = {
    "world": [
        ("BBC World", "https://feeds.bbci.co.uk/news/world/rss.xml"),
        ("Guardian World", "https://www.theguardian.com/world/rss"),
    ],
    "economy": [
        ("BBC Business", "https://feeds.bbci.co.uk/news/business/rss.xml"),
        ("Guardian Economics", "https://www.theguardian.com/business/economics/rss"),
    ],
    "tech": [
        ("BBC Technology", "https://feeds.bbci.co.uk/news/technology/rss.xml"),
        ("Ars Technica", "https://feeds.arstechnica.com/arstechnica/index"),
        ("The Verge", "https://www.theverge.com/rss/index.xml"),
        ("Hacker News 300+", "https://hnrss.org/frontpage?points=300"),
    ],
    "serbia": [
        ("N1 Srbija", "https://n1info.rs/feed/"),
        ("Danas", "https://www.danas.rs/feed/"),
        ("Nova", "https://nova.rs/feed/"),
        ("Vreme", "https://www.vreme.com/feed/"),
        ("Balkan Insight", "https://balkaninsight.com/feed/"),
    ],
    # Desk feeds (show.DESKS). Checked live 2026-12-07; items in the last 3 days in brackets.
    "robotics": [
        ("IEEE Spectrum Robotics", "https://spectrum.ieee.org/feeds/topic/robotics.rss"),  # [1]
        ("The Robot Report", "https://www.therobotreport.com/feed/"),  # [3]
        ("arXiv cs.RO", "https://rss.arxiv.org/rss/cs.RO"),  # empty at weekends
    ],
    "security": [
        ("BleepingComputer", "https://www.bleepingcomputer.com/feed/"),  # [15]
        ("The Hacker News", "https://feeds.feedburner.com/TheHackersNews"),  # [14]
        ("Krebs on Security", "https://krebsonsecurity.com/feed/"),
        ("Schneier on Security", "https://www.schneier.com/feed/atom/"),  # [2]
    ],
    "brain": [
        ("ScienceDaily Mind & Brain", "https://www.sciencedaily.com/rss/mind_brain.xml"),  # [4]
        ("The Transmitter", "https://www.thetransmitter.org/feed/"),  # [2]
        ("Quanta Magazine", "https://api.quantamagazine.org/feed/"),  # [1]
    ],
    "bio": [
        ("ScienceDaily Genetics", "https://www.sciencedaily.com/rss/plants_animals/genetics.xml"),
        ("Nature", "https://www.nature.com/nature.rss"),
    ],
    "design": [
        ("Dezeen", "https://www.dezeen.com/feed/"),  # [15]
        ("Core77", "https://www.core77.com/blog/rss.xml"),
    ],
    "builder": [
        ("Hackaday", "https://hackaday.com/blog/feed/"),  # [7]
    ],
}
# Desk sections publish slowly (Quanta weekly, arXiv not at weekends), so they look back
# further; the continuity check still stops a story from running twice.
SECTION_WINDOW_DAYS: dict[str, float] = {
    "robotics": 4, "security": 2, "brain": 5, "bio": 5, "design": 3, "builder": 3,
}

# Yahoo chart API symbols. Stooq was tried first: it sits behind a JS proof-of-work
# wall (2026-12-05), which is a real block, so it is not used.
MARKETS: list[tuple[str, str]] = [
    ("^GSPC", "S&P 500"),
    ("^IXIC", "Nasdaq"),
    ("^STOXX50E", "Euro Stoxx 50"),
    ("EURUSD=X", "EUR/USD"),
    ("EURRSD=X", "EUR/RSD"),
    ("GC=F", "Gold"),
    ("BZ=F", "Brent oil"),
    ("BTC-USD", "Bitcoin"),
    ("XMR-USD", "Monero"),
]

DEFAULTS: dict = {
    "voice_backend": "kokoro",  # anchor | kokoro | cvoice | espeak
    "anchor_engine": "chatterbox",
    "anchor_voice": "anchor",
    "kokoro_voice": "af_heart",
    "kokoro_speed": 1.0,
    "cvoice_profile": "bogdan-stamenovic",
    "script_model": "opus",
    "feature_model": "opus",
    "window_hours_max": 36,
    "keep_days": 5,
    "agents_json": str(HOME / ".local/state/hotline/agents.json"),
    "hotline_env": str(HOME / "data/hotline/.env"),
    "track_db": str(HOME / ".local/share/track/track.db"),
    "repos_root": str(HOME / "data"),
    "out_root_preferred": "/mnt/offload/morning-brief",
    "play_deadline": "08:58",
    # Ask running agents what belongs in the brief and wait this long for their answers.
    "interviews": True,
    "interview_wait_min": 8,
    "renderer": "motion",  # motion (Remotion, animated) | ffmpeg (static frames); motion falls back to ffmpeg
}


@dataclass
class Settings:
    values: dict = field(default_factory=dict)

    def __getitem__(self, key: str):
        return self.values[key]

    @property
    def out_root(self) -> Path:
        # /mnt/offload is a nofail loop mount; fall back to the data dir when absent.
        pref = Path(self.values["out_root_preferred"])
        mount = pref.parent
        try:
            mounted = subprocess.run(["mountpoint", "-q", str(mount)]).returncode == 0
        except OSError:
            mounted = False
        if mounted and os.access(mount, os.W_OK):
            return pref / "briefs"
        return DATA_DIR / "briefs"

    @property
    def models_dir(self) -> Path:
        return DATA_DIR / "models"

    @property
    def features_dir(self) -> Path:
        return DATA_DIR / "features"

    @property
    def state_path(self) -> Path:
        return DATA_DIR / "state.json"


def load() -> Settings:
    values = dict(DEFAULTS)
    if CONFIG_PATH.exists():
        values.update(json.loads(CONFIG_PATH.read_text()))
    return Settings(values)


def read_env_file(path: str) -> dict[str, str]:
    out: dict[str, str] = {}
    p = Path(path)
    if not p.exists():
        return out
    for line in p.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        out[k.strip()] = v.strip().strip('"').strip("'")
    return out
