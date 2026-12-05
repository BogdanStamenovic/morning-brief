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

# Remotion (the animated renderer) needs ~300 MB of node_modules plus its headless
# Chrome. Root is tight, so they live on /mnt/offload when it is mounted and are
# symlinked in; npm itself refuses a symlinked node_modules, hence the separate dir.
# Failure is not fatal: brief.py falls back to the ffmpeg renderer.
motion_deps() {
  command -v npm >/dev/null || { echo "morning-brief: npm missing; animated renderer disabled" >&2; return 0; }
  local deps cache
  if mountpoint -q /mnt/offload && [ -w /mnt/offload ]; then
    deps=/mnt/offload/morning-brief/motion-deps; cache=/mnt/offload/npm-cache
  else
    deps="$DATA/motion-deps"; cache="$HOME/.npm"
  fi
  mkdir -p "$deps"
  cp motion/package.json motion/package-lock.json "$deps/"
  if (cd "$deps" && npm ci --cache "$cache" --no-audit --no-fund --loglevel=error); then
    [ -L motion/node_modules ] || rm -rf motion/node_modules
    ln -sfn "$deps/node_modules" motion/node_modules
    (cd motion && npx --no-install remotion browser ensure >/dev/null) ||
      echo "morning-brief: remotion browser download failed; animated renderer will retry at render" >&2
  else
    echo "morning-brief: npm ci failed; the ffmpeg renderer will be used" >&2
  fi
}

dirs() {
  mkdir -p "$DATA/features" "$CONF"
}

UNIT="$HOME/.config/systemd/user/morning-brief-serve.service"
PORT=4470
TS_PORT=8470

service() {
  # Tailnet-only viewing of the briefs: Discord caps bot uploads at 10 MB.
  mkdir -p "$(dirname "$UNIT")"
  cat > "$UNIT" <<UNITEOF
[Unit]
Description=morning-brief: read-only localhost server for the briefs (proxied tailnet-only)

[Service]
ExecStart=$PWD/.venv/bin/morning-brief -q serve --port $PORT
Restart=on-failure

[Install]
WantedBy=default.target
UNITEOF
  systemctl --user daemon-reload
  systemctl --user enable -q morning-brief-serve.service
  systemctl --user restart morning-brief-serve.service
  if command -v tailscale >/dev/null; then
    tailscale serve --bg --https=$TS_PORT http://127.0.0.1:$PORT >/dev/null 2>&1 \
      || echo "morning-brief: tailscale serve :$TS_PORT failed (needs operator rights); local only" >&2
  fi
}

case "${1:-}" in
  setup)
    deps; models; dirs; motion_deps; service
    .venv/bin/morning-brief doctor >/dev/null || echo "morning-brief: doctor reports problems; run 'morning-brief doctor'" >&2
    # Daily wake tasks; --if-missing keeps a time he already chose across reinstalls.
    .venv/bin/morning-brief schedule --if-missing || echo "morning-brief: could not schedule (is wake installed?)" >&2
    ;;
  update)
    deps; models; dirs; motion_deps; service
    ;;
  remove)
    # The daily wake tasks are named mb-*; cancel them so nothing fires into a removed tool.
    if command -v wake >/dev/null; then
      for id in $(wake list 2>/dev/null | awk '/mb-(run|play)/{print $1}'); do wake cancel "$id" || true; done
    fi
    systemctl --user disable --now -q morning-brief-serve.service 2>/dev/null || true
    rm -f "$UNIT"; systemctl --user daemon-reload
    command -v tailscale >/dev/null && tailscale serve --https=$TS_PORT off >/dev/null 2>&1 || true
    rm -rf .venv motion/node_modules /mnt/offload/morning-brief/motion-deps "$DATA/motion-deps"
    if [ -t 0 ]; then
      read -r -p "Delete briefs, features, state and models in $DATA? [y/N] " a
      [ "$a" = y ] && rm -rf "$DATA" /mnt/offload/morning-brief && echo "deleted" >&2
    else
      echo "morning-brief: kept user data in $DATA (non-interactive; delete by hand if wanted)" >&2
    fi
    ;;
  *) echo "usage: $0 setup|update|remove" >&2; exit 2 ;;
esac
