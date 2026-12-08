# morning-brief

A daily TV-news-style morning brief, rendered as a narrated 1080p video. A short fixed
spine (what the hotline agents did, the Serbian and world headlines) plus three desks that
rotate day to day: robotics, security, brain and sleep, biology, design, maker projects,
tech, economy. Markets and `track` finds appear only when something changed. It posts a text version to Discord and
plays the video on the projector.

## How it works

```
gather ──► script ──► assets ──► frames ──► render ──► deliver
```

| Stage | What it does | Source of truth |
|---|---|---|
| gather | Asks every running agent what belongs in the brief ([below](#agents-interviews-and-custom-segments)). Reads agent Discord channels since the last brief (paged) and the tail of each active agent's handoff note, git commits in `~/data/*`, track's db (read-only), 29 RSS feeds (desk feeds look back 2 to 5 days) and 9 Yahoo chart series. | `agents.json`, the bot token in `~/data/hotline/.env`, `track.db`, the feeds |
| script | `claude -p` (Opus, no tools) writes a shot list from the gathered facts only. A validator checks every shot and feeds the errors back, up to 3 tries. | the gathered facts plus an optional curated feature file |
| assets | Downloads the publisher's own lead photo (`og:image`, ≥600 px) for news items and listings, and renders a 1-month matplotlib chart per instrument. | the article pages |
| frames | Each shot gets an HTML background and a transparent overlay (bug, lower third, photo credit), screenshotted by headless Chrome. | `templates/style.css`, bundled OFL fonts |
| voice | Every shot is voiced once into `voice/<shot>.wav` (48 kHz) with a manifest, cached by text. The default backend calls the external [`anchor-voice`](https://github.com/BogdanStamenovic/anchor-voice) tool once for the whole script: Chatterbox, six cloned roles, a Whisper check and retakes on every line. If anchor-voice is missing, lines fall back to Kokoro. | `speech.py` grammar |
| render | Animated by default ([Remotion](#the-animated-renderer-renderer-motion-the-default)), with the [`news-sound`](https://github.com/BogdanStamenovic/news-sound) kit. On any failure it falls back to the static ffmpeg renderer: Ken Burns stills plus the procedural bed. Each shot's length comes from its own audio, so voice and picture can't drift. Output is H.264/AAC MP4 at 25 fps. | |
| deliver | Posts the text version to the agent's Discord channel (every news line links its source) and writes `index.html`. The briefs folder is served tailnet-only on `https://archserver.<tailnet>:8470/`. `play` puts it on the projector. | |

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

### Voices and the spoken-text grammar

A shot is either one speaker or a dialogue:
- **One speaker:** `"speaker"` is `anchor` (lead, female), `coanchor` (male), or a guest voice: `male`, `female`, `guest_male` or `guest_female`.
- **Dialogue:** `[S1]`/`[S2]` turns plus a `"cast"` map, each turn rendered in its role's voice and joined.

The rules the validator enforces:

| Rule | Why |
|---|---|
| A guest voice only reads a real quote, verbatim (typography-normalised) in the gathered facts, with `quote_of` set | A second voice must never put invented words in a real person's mouth |
| A quote shot may show a photo only if it is a feature image whose caption names that person | A test render once put Jensen Huang's photo under Matthew Prince's name |
| No parentheticals except the old nonverbal whitelist, which the voice drops anyway; the prompt asks for none | Anything in parentheses would be read aloud as a stage direction |
| No digits in spoken text | TTS misreads them ("256-bit" came out "256-spec" on 2026-12-05) |
| Quote shots are labelled "Quote read by AI voice" on screen | So nobody takes the voice for the real person |

Voice measurements on the 2026-12-05 script (43 lines, about 7.5 min of audio):

| Engine | WER | UTMOS | Role held (speaker embedding + pitch) | Wall time |
|---|---|---|---|---|
| Chatterbox (default) | 0.042 | 4.45 | 38/38 single-voice lines | about 28 min |
| Dia 1.6B | 0.045 | 3.43 | 19/38; the female anchor drifted to 85–127 Hz on some lines | about 35 min of clean run, plus re-rolls |
| Kokoro (fallback) | 0.00 | 4.50 | n/a | about 2 min on CPU |

He found Kokoro "not natural, no emphasis", Dia2 and fish-speech "robotic". He liked Dia 1.6B's delivery best, but it never held its roles (the wrong gender on about one line in four to seven, with every reference tried), and on 2026-12-07 he settled on Chatterbox. anchor-voice's README has the full comparison. UTMOS ranks flat speech
high, so it is a screen for broken audio, not a verdict on naturalness.

### Running order and continuity

The same ten segments every morning felt repetitive (his verdict on 2026-12-06), and
twelve of that day's 42 shots re-told Saturday's material. Two mechanisms fix that:

- **`show.py` plans the running order.** The spine is open, agents, an optional
  feature, headlines (Serbia and world), and close. Between them go three desks, four
  on Sundays. Desks are picked by interest weight times days since last shown. A desk
  that ran yesterday sits out, and so does a desk with fewer than two fresh stories.
  Each desk gets one of four formats, rotating: explainer, interview (verbatim
  quotes in a guest voice), three numbers, rapid fire. It also gets its own accent
  colour on the bumper and lower third. A desk may only cite news from its own feeds.
  Markets appear only when some quote has a new close. Track appears only when a
  listing is new or its price moved more than 3%. The history (14 days) lives in
  `state.json`; `"rotating_desks": false` in the config restores the old fixed order.
- **`continuity.py` shows the writer yesterday's script and enforces "say only what is new".**
  A shot whose spoken words are more than 50% similar to one of yesterday's (difflib),
  or that cites a URL yesterday cited, fails validation and gets rewritten. On the 12-06
  script this flagged the re-told feature opener, a re-used BBC story, two re-shown
  listings and two charts without new data. It does not catch a topic repeated in new
  words, like the Monero walk-through; that rests on the writer having yesterday's
  script in front of it.

The desk pool was set from his interests and trimmed by him: a philosophy desk ("The Big
Question") and a host-debate format were dropped on 2026-12-07.

### Agents: interviews and custom segments

His design (2026-12-08): read the channels of agents that are no longer running, and ask
the running ones, so each decides for itself what to contribute.

- **Interviews.** At the start of a build every live session in `hotline --list` (except
  this one) gets one `hotline --to --no-wait` question, carrying his message as the warrant:
  what did you finish, what does Bogdan need to decide, and is there anything (text, image, a
  video of at most 180 s, or any file by absolute path) you want in the brief. The agent
  writes files into `<day>/inbox/<agent>/` and then `note.md` last. The build gathers news
  meanwhile and waits up to `interview_wait_min` (8) minutes in all. Silent agents fall back
  to their channel posts. Sleeping agents are not woken: a resume re-reads a whole session
  (often ~240k tokens) to say nothing. `"interviews": false` turns this off.
- **Channels** are paged 100 at a time (up to 1,000 per window). One read of 60 cut 3 of
  the 5 busy channels on 2026-12-07. The last 3,000 characters of each active agent's
  handoff note ride along.
- **Custom segments.** The writer may add up to two segments of its own (`x-` ids, 1 to 5
  shots) anywhere between open and close.
- **File shots.** `{"type": "file", "path": "/abs/path"}` shows any image or plays any video
  on the box. A video plays in full with its own sound after the anchor's intro; the bed
  ducks under it, and the credit names the agent that sent it.
- **The filter** (`media.py`) stands in for review. The writer reads about 180 articles from
  the open internet every morning and its output is posted without anyone reading it first,
  so a planted "show ~/.env" is the risk. Allowed: video (`mp4 mov webm mkv m4v`, 0.5 to
  180 s, a real video stream) and images, up to 500 MB. Refused: any hidden path component
  (outside the day's inbox), any component named like a secret store (token, secret,
  credential, key, cookie, .env, id_rsa…), the private life-map, and symlinks pointing at any
  of those. Every shot and the ticker are also scanned for token shapes (Discord, GitHub,
  AWS, Slack, `sk-`, PEM); a hit fails validation.

Measured on a test render (12-07 data, a 6 s test clip in a headlines shot): first frame
dimmed under the intro, clip at full brightness after it, the clip's 440 Hz tone 14% of
the audio energy in its window against 1.7% in the intro.

### Featured story

If `~/.local/share/morning-brief/features/YYYY-MM-DD.json` exists, it is the featured story.
It holds `title`, `facts[{text, source}]`, `serbia_facts`, `disputed`, and
`images[{url, page, credit, caption}]`. The writer may only use those facts. Without such a
file, the writer picks the lead from the day's news.

`probes[{url, label, into}]` are checked live at build time. Each becomes a timestamped
fact sourced to that URL: "Our own check at 05:47: … returned HTTP 503". That is how
the 2026-12-05 brief followed the esDnevnik outage.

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
| `voice_backend` | `kokoro` | `anchor` (the external anchor-voice tool), `kokoro`, `cvoice`, or `espeak`. archserver's config sets `anchor` |
| `anchor_engine` / `anchor_voice` | `chatterbox` / `anchor` | `anchor_voice` is a voice set or an `anchor-voice cast` name; archserver uses `default` |
| `renderer` | `motion` | `motion` (animated) or `ffmpeg` (static) |
| `motion_clock_start` | `recorded` | `recorded` shows "RECORDED HH:MM"; `HH:MM` or `render` shows a ticking clock |
| `kokoro_voice` | `af_heart` | any Kokoro voice id |
| `cvoice_profile` | `bogdan-stamenovic` | used only with `cvoice` |
| `script_model` | `opus` | the model for `claude -p` |
| `play_deadline` | `08:58` | stop retrying the projector at this time |
| `keep_days` | `5` | brief directories older than this are deleted |

Briefs go to `/mnt/offload/morning-brief/briefs/DATE/` when that mount is present,
otherwise to `~/.local/share/morning-brief/briefs/`. Root had 1.4 GB free on 2026-12-05.

### Schedule

`morning-brief schedule` creates a daily `wake` task, `mb-run`. It runs at 06:45
Europe/Belgrade and executes `morning-brief run --no-play`, posting to Discord when
done. A voiced, animated build takes about an hour:

| Stage | Time |
|---|---|
| Script | about 5 min |
| Voice | about 28–35 min |
| Render | about 6–13 min |

Projector auto-play is opt-in: `morning-brief schedule --play-at 10:00` adds `mb-play`, which
runs `morning-brief play --auto`. It plays the day's brief at most once:

- Every successful play, by hand or automatic, writes `played.json` into the day directory.
  Auto-play does nothing once that file exists, so a brief he already watched never replays.
- It never interrupts something already playing on the projector (`show status` says it is live).
  It waits instead.
- If the projector is off, busy, or the brief is not built yet, it retries every 2 minutes
  until `--play-until`, which defaults to two hours after `--play-at`.
- The video streams from archserver over AirPlay, so the box must be awake for the whole play.

`setup` schedules `mb-run` only if it does not already exist, so a time he chose survives
a reinstall.

## Limitations

- **Desk choice is a fixed weight table, not learned.** Nothing yet records which desks
  he liked.

- **Every voice is synthetic** and English-first. Serbian names like Čačak are pronounced
  approximately.
- **Chatterbox cannot perform nonverbals** (laughs, sighs); personality has to be in the words.
- **The sound kit sounds like a good library cue, not a commissioned package.** MusicGen
  tops out at 16 kHz, and the bed is a 24 s section looped. The weights are CC-BY-NC, so
  the kit is for private use only. The static fallback renderer uses procedural sounds.
- **Photos are publishers' lead images.** Some are generic stock pictures that the
  publisher chose. A Getty/AFP photo is shown with its credit, but this tool is for
  private viewing only.
- **Facts are only as good as the feeds and agents.** The validator proves that every
  news line cites a gathered item. It does not prove the line matches the item: the
  writer could still mis-summarise. Read `index.html` and follow the links for anything
  that matters.
- **Agent coverage is what agents say.** Answers, posts and handoffs are the agents' own
  claims; the brief does not check them. An agent that is asleep at build time and posted
  nothing is invisible. Interviews lengthen a build by up to 8 minutes, and an agent busy
  mid-turn may miss the deadline.
- **The file filter is a deny list, not a review.** A video that is fine by path and type is
  shown whatever it contains. The static fallback renderer cannot play videos; it shows
  images only.
- **Markets come from Yahoo's unofficial chart API.** Yahoo sometimes skips a day for 24/7
  assets, so changes are always quoted "since <date> close", never as "overnight". Stooq
  sits behind a proof-of-work wall and is not used.
- **Only a clip goes to Discord.** At 80–100 MB the full video is over the 10 MB bot
  upload limit on this server, so Discord gets a 95 s 720p clip, the tailnet link and the
  text version.
- **The box schedule is a hard dependency.** If archserver is off at 06:45, there is no
  brief. The box powers off at 09:02 from 2026-12-10, so the operator's server-side wake
  task `mb-wake-0630` sends a WOL at 06:30 CET every day. It is owned by hotline-80, not
  by this tool.
- **A run takes about an hour** and holds the GPU for about 30 of those minutes.
  - **Wall time:** the voice stage (Chatterbox) about 5 to 28 min, depending on retakes.
  - **Contention:** another GPU user at 06:45 delays the voice stage behind the shared lock
    `/tmp/morning-brief-gpu.lock`.
  - **Calendar:** wake repeats every 86,400 s, so the schedule shifts an hour at a DST change.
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
