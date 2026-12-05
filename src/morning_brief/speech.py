"""The spoken-text grammar shared by the script, the voices and the text version.

A shot's `say` may contain:
- Dia-style nonverbals from a fixed whitelist, e.g. "(clears throat)". Anything else
  in parentheses is rejected, so a stage direction is never read aloud.
- [S1]/[S2] turns, when the shot is a dialogue; `cast` maps S1/S2 to speaker roles.
"""

from __future__ import annotations

import re

# Dia 1.6B's trained tags (its README: unlisted tags cause artifacts). "(chuckles)" made
# 15 s of non-speech in 3 of 4 takes on 2026-12-05; the trained form is "(chuckle)".
NONVERBALS = ("laughs", "chuckle", "clears throat", "sighs", "gasps", "sniffs", "inhales",
              "exhales", "groans", "coughs")
# Host roles may speak freely; the others voice real people and only verbatim quotes.
HOSTS = {"anchor", "coanchor"}
GUESTS = {"male", "female", "guest_male", "guest_female"}
SPEAKERS = HOSTS | GUESTS

_PAREN = re.compile(r"\(([^)]*)\)")
_TURN = re.compile(r"\[(S[12])\]")


def nonverbals_in(text: str) -> list[str]:
    return [m.group(1).strip().lower() for m in _PAREN.finditer(text)]


def bad_parentheticals(text: str) -> list[str]:
    return [n for n in nonverbals_in(text) if n not in NONVERBALS]


def strip_nonverbals(text: str) -> str:
    return re.sub(r"\s+", " ", _PAREN.sub(" ", text)).strip()


def turns(text: str) -> list[tuple[str, str]]:
    """[("S1", "..."), ("S2", "...")] for a dialogue; [] when there are no tags."""
    parts = _TURN.split(text)
    if len(parts) < 3:
        return []
    out = []
    for i in range(1, len(parts) - 1, 2):
        chunk = parts[i + 1].strip()
        if chunk:
            out.append((parts[i], chunk))
    return out


def plain(text: str) -> str:
    """What the words are, for counting and for verbatim checks."""
    return strip_nonverbals(_TURN.sub(" ", text))


def readable(shot: dict) -> str:
    """The text version for Discord or the page: names instead of tags, no nonverbals."""
    t = shot.get("say", "")
    tt = turns(t)
    if not tt:
        return strip_nonverbals(t)
    cast = shot.get("cast") or {}
    names = shot.get("cast_names") or {}
    lines = []
    for tag, chunk in tt:
        who = names.get(tag) or cast.get(tag, tag)
        lines.append(f"{who}: {strip_nonverbals(chunk)}")
    return " / ".join(lines)
