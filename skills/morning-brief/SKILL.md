---
name: morning-brief
description: Produce, replay or inspect Bogdan's daily TV-style morning brief (agents overnight, track finds, Serbia/world/economy/tech news, markets, a featured story) as a narrated video on the projector plus a sourced text version in Discord. Use when asked for the morning brief, to replay it, to add a featured story for a given day, or to check why a brief failed.
---

# morning-brief

```bash
morning-brief run                    # gather -> script -> render -> post -> play
morning-brief run --no-play --fresh  # rebuild today's without the projector
morning-brief play [DATE] [--wait-until HH:MM]
morning-brief post [DATE]            # repost the text version to Discord
morning-brief status                 # latest report.json (checks, timings)
morning-brief doctor
```

## Featuring a story on a given day

Write `~/.local/share/morning-brief/features/YYYY-MM-DD.json` before the run:

```json
{"title": "...", "facts": [{"text": "...", "source": "https://..."}],
 "serbia_facts": [], "disputed": ["..."],
 "images": [{"url": "https://...jpg", "page": "https://...", "credit": "BBC"}]}
```

The scriptwriter may only use those facts. Every fact needs a source URL you actually
read. Images must be real publisher photos, never generated pictures presented as news.

## Rules

- The projector is in his room. `play` only runs inside his morning window or when he asks.
- A stage's output is cached in the day dir; delete the file or use `--fresh` to redo it.
- `report.json` -> `checks.news_shots_unsourced` must be 0 and `audio_present` true.
