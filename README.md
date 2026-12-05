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

### The animated renderer (`renderer: "motion"`, the default)

The render stage normally runs the Remotion project in `motion/` (React rendered to
MP4 by headless Chrome) instead of the static frames + ffmpeg path. `motion.py` writes
`DAY/motion/plan.json`, which lays the whole show out in frames, and a public dir of
the photos, fonts, sounds and per-shot voice it refers to. Then it runs
`npx remotion render`. If anything in that path fails (Node or Remotion missing, a
render error, a timeout), `brief.py` logs it and falls back to the ffmpeg renderer, so
an animation bug costs the look, never the brief.

| Piece | What it does |
|---|---|
| Open | 8 to 12 s (the theme's slam mark plus 5.5 s; 12 s with the current kit): light sweeps and streaks, a rotating wireframe globe with pulsing city dots (Belgrade in red), a 3D-extruded MORNING BRIEF logo that slams in on the open theme's `slam_s` mark with a flash, a lens flare and a camera shake, then the date, a LIVE bug, and a red whip wipe into the show. |
| Bumpers | 2 s per segment: a skewed red panel wipes over the previous shot, the segment title lands with tracking compression between two rule lines, and the next shot wipes the red away. Each has a sting and a whoosh. The feature segment gets a gold flashing FEATURED REPORT plate and the `breaking_alert` sound. |
| Lower thirds | The tag slides in, the white bar wipes open, the title rises out of a mask, a sheen passes; on exit it whips off left with a speed blur. A whoosh on each entry. Feature shots get a gold tag and a permanent FEATURED strap top right. |
| Chrome | A permanent bug (MORNING BRIEF with a periodic sheen, the date, a live-ticking Belgrade clock with a blinking dot) and a crawl ticker with the script's ticker items. |
| Photos | Ken Burns with parallax: a pre-blurred, darkened copy fills the frame and drifts one way, the sharp photo drifts the other. Credit tag. |
| Charts | Drawn natively in SVG from `facts.json` series: the line draws on with a glowing pen, the area fills under it, the value counts along, colour by month direction, and the change badge lands at the end. |
| Market board | Rows slide in staggered, each with a sparkline that draws on, values and changes counting up. |
| Cards, agents, listing | Staggered reveals; the listing price counts up and the stock badge pops in. |
| Quotes | A shot with `quote_of` and no turns becomes a pull-quote card: big quote mark, the text revealed line by line in step with the voice, the photo if the shot has one, the attribution, and an always-visible "Quote read by AI voice" label. |
| Dialogue | A shot with `[S1]`/`[S2]` turns and a `cast`: between two hosts, two name plates replace the lower third over the shot's own visual, the speaking one lit with a caption of its turn. With a guest in the cast it becomes a split screen; the guest side has the photo (if the visual is one), a name plate from `cast_names` or `quote_of`, and the AI-voice label. On-screen text goes through `speech.py`, so tags and nonverbals never show. |
| Outro | The close shot's title gives way to a logo slam on the outro theme's hit, then a fade to black. |

**Sync.** Each shot's length is computed from its own voice line exactly as in the
ffmpeg path (lead 0.15 s, 0.7 s on a segment's first shot, 0.35 s tail, the outro on
the last shot), and its audio is written padded to exactly that many frames, starting at
the shot's first frame. Bumpers and the open sit between shots and carry no voice, so
they cannot shift it. Line-by-line quote reveals spread the lines over the speech window
in proportion to their length, and dialogue turns by word count, because the voice gives
no per-turn timings: close, not word-accurate.

**Sound.** The mix happens in Remotion: per-shot voice, the bed looped under everything
with a per-frame volume curve that ducks it under every speech window, the open theme,
stings, whooshes, a hit on chart and board reveals, and the outro theme timed so it ends
with the video. Bed gains are computed from the bed's loudness (the manifest's
`loudness.lufs_i`, else measured with ffmpeg's ebur128) to sit at about -25 LUFS in gaps
and -33 LUFS under speech; the Kokoro voice measures about -19 LUFS. Sounds are placed on
their marks: a sting's `hit_s` on the bumper title landing, a whoosh's middle on the
panel crossing, the outro theme's `hit_s`/`final_hit_s` on the logo. The kit comes from
`~/.local/share/morning-brief/sound/manifest.json` (config `sound_dir`). Until that
exists, or for any sound it lacks, a placeholder kit made from `music.py`'s procedural
sounds is used, written once with the same manifest schema to
`/mnt/offload/morning-brief/sound-placeholder/`:

```json
{"schema": 1, "sounds": {
  "open_theme": {"file": "open_theme.wav", "marks": {"slam_s": 3.6}},
  "bed_loop":   {"file": "bed_loop.wav",   "marks": {"loop_start_s": 0, "loop_end_s": 20.0}},
  "segment_sting_1": {"file": "segment_sting_1.wav"}, "whoosh_1": {"file": "whoosh_1.wav"},
  "hit_1": {}, "riser_1": {}, "ticker_tick": {}, "breaking_alert": {},
  "outro_theme": {"file": "outro_theme.wav", "marks": {"hit_s": 2.2}}}}
```

The reader is tolerant: a list of entries, marks as `*_s` keys on the entry, or wavs
the manifest does not list all work.

**Config keys** (all optional): `renderer` (`motion` or `ffmpeg`), `motion_concurrency`
(default 8), `motion_clock_start` (`HH:MM` shown on the clock at the start; default the
render time on the brief's own day, else 08:30), `motion_browser` (a Chrome binary
instead of Remotion's headless shell), `motion_timeout_s` (2700), `motion_tmp`
(Remotion's temp dir; default `/mnt/offload/morning-brief/tmp`, because `/tmp` is RAM),
`motion_keep_public` (keep the public dir after a render).

**Working on the look:** `cd motion && npx remotion studio src/index.ts`, then load a
day's `plan.json` as props (render with `motion_keep_public` so its public dir is still
there, and pass `--public-dir`).

**Remotion licence:** Remotion is free for individuals and small companies; this is a
personal, non-commercial tool, which is covered. A company of more than three people
would need a Remotion company licence.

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
- **The animated render is CPU-bound and shares the box.** Measured on the 2026-12-05
  data (586 s of video, 14,655 frames, concurrency 8): 520 s wall time with load around
  11, about 28 frames/s, 105 MB. With MusicGen and Dia jobs running alongside, the same
  render's first estimate was 26 minutes. Nothing in it needs the GPU.
- **The animated renderer is not a broadcast tool.** There is no anchor on camera, the
  "3D" logo is layered text shadows under a CSS perspective, and the globe is a wireframe
  without coastlines. Motion blur is a short CSS blur while an element moves fast, not
  real temporal blur.
- **Dialogue and quote timing is estimated.** Lines and turns are spread over the speech
  window by length; a fast or slow read drifts the highlight by up to a second or so. The
  voice itself is always in sync.
- **Remotion needs ~780 MB on disk** (node_modules plus its headless Chrome and webpack
  cache) and up to ~1 GB of temp space per render. Both go on /mnt/offload; if it is
  missing or full, the render falls back to /tmp or to the ffmpeg renderer.
