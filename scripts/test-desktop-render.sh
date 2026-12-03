#!/usr/bin/env bash
# Run after editor import; Xvfb/Mesa is a desktop rendering smoke, not a phone test.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
GODOT_BIN="${GODOT_BIN:-godot}"
: "${VP_RENDER_SCREENSHOT:?Set VP_RENDER_SCREENSHOT to the output PNG path}"
source "$ROOT/scripts/godot-log-check.sh"
log="$(mktemp)"
trap 'rm -f "$log"' EXIT
rm -f "$VP_RENDER_SCREENSHOT"
if ! timeout 120s xvfb-run -a -s '-screen 0 1280x720x24 +extension GLX' \
  env LIBGL_ALWAYS_SOFTWARE=1 "$GODOT_BIN" --path "$ROOT/mobile" \
  --display-driver x11 --rendering-method gl_compatibility --audio-driver Dummy \
  --resolution 1280x720 --script "$ROOT/scripts/check-render.gd" 2>&1 | tee "$log"; then
  exit 1
fi
godot_log_is_clean "$log"
grep -q '^VP_RENDER_PASS:' "$log" || { echo 'FAIL: graphical smoke did not emit its completion marker' >&2; exit 1; }
[[ -s "$VP_RENDER_SCREENSHOT" ]] || { echo 'FAIL: rendered screenshot missing' >&2; exit 1; }
echo 'Desktop software rendering smoke passed; no Android device was tested.'
