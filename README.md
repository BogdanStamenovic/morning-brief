# morning-brief

A daily TV-news-style morning brief, rendered as a narrated 1080p video. It covers what
the hotline agents achieved overnight, the best `track` finds, Serbian, world, economy
and tech news, markets, and a featured story. It posts a text version to Discord and
plays the video on the projector.

## How it works

```
gather ──► script ──► assets ──► frames ──► render ──► deliver
```

| Stage | What it does | Source of truth |
|---|---|---|
| gather | Reads agent Discord channels since the last brief, git commits in `~/data/*`, track's db (read-only), 15 RSS feeds and 9 Yahoo chart series. | `agents.json`, the bot token in `~/data/hotline/.env`, `track.db`, the feeds |
| script | `claude -p` (Opus, no tools) writes a shot list from the gathered facts only. A validator checks every shot and feeds the errors back, up to 3 tries. | the gathered facts plus an optional curated feature file |
| assets | Downloads the publisher's own lead photo (`og:image`, ≥600 px) for news items and listings, and renders a 1-month matplotlib chart per instrument. | the article pages |
| frames | Each shot gets an HTML background and a transparent overlay (bug, lower third, photo credit), screenshotted by headless Chrome. | `templates/style.css`, bundled OFL fonts |
| render | Kokoro TTS per shot. Each clip's length is set from its own audio, so voice and picture can't drift. Ken Burns on photos, ffmpeg concat, a synthesized music bed ducked under the voice, an intro sting and stingers, a scrolling ticker. Output is H.264/AAC MP4 at 25 fps. | |
| deliver | Posts the text version to the agent's Discord channel (every news line links its source), writes `index.html`, and runs `show video` on the projector, retrying until a deadline. | |

Each stage writes into the day's directory and is reused on a rerun, so a failed run
resumes where it broke (`--fresh` redoes everything).

What the validator enforces:

| Check | What it requires |
|---|---|
| Segment order | `open, agents, track, feature, serbia, world, economy, tech, markets, close` |
| News sources | Every shot in feature/serbia/world/economy/tech cites a gathered news id or a URL from the feature file |
| Visuals | Every visual points at something that exists: a photo that downloaded, a chart that rendered, a real listing id |
| Spoken text | No URLs or markdown in spoken text; 800–1400 words in total |

`report.json` records the measured outcome of each run: duration, speech seconds, audio
RMS, shot counts, unsourced news shots (must be 0), voice backends used, and per-stage
timings.

### Featured story

If `~/.local/share/morning-brief/features/YYYY-MM-DD.json` exists, it is the featured story.
It holds `title`, `facts[{text, source}]`, `serbia_facts`, `disputed`, and
`images[{url, page, credit}]`. The writer may only use those facts. Without such a file,
the writer picks the lead from the day's news.

## Install

```bash
ownbox install morning-brief
```

`setup` creates a Python 3.12 venv, installs the dependencies, downloads Kokoro int8
(92 MB) and its voices (28 MB) to `~/.local/share/morning-brief/models`, and runs
`doctor`.

`update` re-installs and keeps every brief, feature file and the state.

`remove` cancels the `mb-*` wake tasks and deletes the venv. It asks before deleting
data; without a TTY it keeps the data.

It needs these on the host: `ffmpeg`, `google-chrome-stable`, `claude`, and `uv`.
`espeak-ng` is an optional fallback voice; `show` and `hotline-say` handle delivery.

## Usage

```bash
morning-brief run                 # today's brief: gather, render, post, play
morning-brief run --no-play --no-post --fresh
morning-brief run --dry-run       # show the window and output dir, change nothing
morning-brief play [DATE] [--wait-until 08:58]
morning-brief post [DATE]         # repost the text version
morning-brief status              # latest report.json and state
morning-brief doctor
```

| Exit code | Meaning |
|---|---|
| 0 | success |
| 1 | a stage failed (the error is on stderr) |
| 2 | usage error |

Config lives in `~/.config/morning-brief/config.json`. Every key is optional; the
defaults are in `config.py`. Useful keys:

| Key | Default | Notes |
|---|---|---|
| `voice_backend` | `kokoro` | `kokoro`, `cvoice` (a local cloned voice), or `espeak` |
| `kokoro_voice` | `af_heart` | any Kokoro voice id |
| `cvoice_profile` | `bogdan-stamenovic` | used only with `cvoice` |
| `script_model` | `opus` | the model for `claude -p` |
| `play_deadline` | `08:58` | stop retrying the projector at this time |
| `keep_days` | `5` | brief directories older than this are deleted |

Briefs go to `/mnt/offload/morning-brief/briefs/DATE/` when that mount is present,
otherwise to `~/.local/share/morning-brief/briefs/`. Root had 1.4 GB free on 2026-12-05.

### Schedule

There are two daily `wake` tasks on archserver:

| Task | When | What it does |
|---|---|---|
| `mb-run` | 07:30 Europe/Belgrade | runs `morning-brief run --no-play` and posts the text version when it is ready |
| `mb-play` | 08:30 Europe/Belgrade | runs `morning-brief play --wait-until 08:58` |

Splitting generation from playback keeps the projector quiet while he may still be asleep.

## Limitations

- **The anchor is synthetic.** It is Kokoro, not a person, and it is English-only in
  practice: Serbian names like Čačak are pronounced approximately.
- **The music is procedural** additive synthesis: serviceable, plainly not a composer's
  work.
- **Photos are publishers' lead images.** Some are generic stock pictures that the
  publisher chose. A Getty/AFP photo is shown with its credit, but this tool is for
  private viewing only.
- **Facts are only as good as the feeds and agents.** The validator proves that every
  news line cites a gathered item. It does not prove the line matches the item: the
  writer could still mis-summarise. Read `index.html` and follow the links for anything
  that matters.
- **Agent coverage is channel-based.** An agent that worked but posted nothing is
  invisible. Messages are capped at 60 per channel per window.
- **Markets come from Yahoo's unofficial chart API.** Yahoo sometimes skips a day for 24/7
  assets, so changes are always quoted "since <date> close", never as "overnight". Stooq
  sits behind a proof-of-work wall and is not used.
- **The video does not go to Discord.** At 50–100 MB it is over the bot upload limit;
  Discord gets the text version and the local path.
- **The box schedule is a hard dependency.** If archserver is off at 07:30, there is no
  brief (see the report for the post-2026-12-09 poweroff plan).
- **A run takes about 15 minutes, almost all of it on the CPU**: voice synthesis and the
  1080p Ken Burns encode.
