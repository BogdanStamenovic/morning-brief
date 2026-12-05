#!/usr/bin/env bash
# Full lifecycle for ownbox: setup | update | remove. Run from the checkout.
# Idempotent and rollback-safe: user data (briefs, features, state, models) lives
# outside the checkout and is never touched by setup/update.
set -euo pipefail
cd "$(dirname "$0")"

DATA="$HOME/.local/share/morning-brief"
MODELS="$DATA/models"
CONF="$HOME/.config/morning-brief"
KOKORO_URL="https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0"

need() { command -v "$1" >/dev/null 2>&1 || { echo "morning-brief: missing $1 ($2)" >&2; MISSING=1; }; }

deps() {
  MISSING=0
  need uv "python env manager"
  need ffmpeg "video render"
  need google-chrome-stable "frame render (headless screenshots)"
  need claude "script writer (claude -p)"
  need espeak-ng "fallback voice (optional)" || true
  [ "$MISSING" = 0 ] || echo "morning-brief: install the missing tools above; continuing" >&2
  # Python 3.12: onnxruntime had no wheel for the box's 3.14 when this was written.
  [ -x .venv/bin/python ] || uv venv -q --python 3.12 .venv
  uv pip install -q --python .venv/bin/python -e .
}

models() {
  mkdir -p "$MODELS"
  for f in kokoro-v1.0.int8.onnx voices-v1.0.bin; do
    if [ ! -s "$MODELS/$f" ]; then
      echo "morning-brief: downloading $f" >&2
      curl -fsSL -o "$MODELS/$f.part" "$KOKORO_URL/$f" && mv "$MODELS/$f.part" "$MODELS/$f"
    fi
  done
}

dirs() {
  mkdir -p "$DATA/features" "$CONF"
}

case "${1:-}" in
  setup)
    deps; models; dirs
    .venv/bin/morning-brief doctor >/dev/null || echo "morning-brief: doctor reports problems; run 'morning-brief doctor'" >&2
    # Daily wake tasks; --if-missing keeps a time he already chose across reinstalls.
    .venv/bin/morning-brief schedule --if-missing || echo "morning-brief: could not schedule (is wake installed?)" >&2
    ;;
  update)
    deps; models; dirs
    ;;
  remove)
    # The daily wake tasks are named mb-*; cancel them so nothing fires into a removed tool.
    if command -v wake >/dev/null; then
      for id in $(wake list 2>/dev/null | awk '/mb-(run|play)/{print $1}'); do wake cancel "$id" || true; done
    fi
    rm -rf .venv
    if [ -t 0 ]; then
      read -r -p "Delete briefs, features, state and models in $DATA? [y/N] " a
      [ "$a" = y ] && rm -rf "$DATA" /mnt/offload/morning-brief && echo "deleted" >&2
    else
      echo "morning-brief: kept user data in $DATA (non-interactive; delete by hand if wanted)" >&2
    fi
    ;;
  *) echo "usage: $0 setup|update|remove" >&2; exit 2 ;;
esac
