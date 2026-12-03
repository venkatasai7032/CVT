#!/usr/bin/env bash
# Export the Android preset's resource pack and run it in an isolated directory.
# Godot 4.4.1 --export-pack uses non-debug export features even for this preset.
# This does not create, sign, install, or emulate an Android APK.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
GODOT_BIN="${GODOT_BIN:-godot}"
source "$ROOT/scripts/godot-log-check.sh"
resolved="$(command -v "$GODOT_BIN" || true)"
if [[ -z "$resolved" ]]; then
  echo "Godot executable not found. Set GODOT_BIN to Godot 4.4.1." >&2
  exit 1
fi
GODOT_BIN="$(cd "$(dirname "$resolved")" && pwd)/$(basename "$resolved")"
version="$("$GODOT_BIN" --version)"
if [[ "$version" != 4.4.1.* ]]; then
  echo "Expected Godot 4.4.1, got: $version" >&2
  exit 1
fi
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
mkdir -p "$tmp/isolated" "$tmp/config" "$tmp/data" "$tmp/cache"
log="$tmp/godot.log"
run_godot() {
  if ! "$GODOT_BIN" "$@" 2>&1 | tee "$log"; then return 1; fi
  local mode=strict arg
  for arg in "$@"; do
    if [[ "$arg" == --import ]]; then mode=headless-import; fi
  done
  godot_log_is_clean "$log" "$mode"
}
run_godot --headless --editor --path "$ROOT/mobile" --import
pack="$tmp/android-preset-resources.pck"
run_godot --headless --path "$ROOT/mobile" --export-pack 'Android Debug' "$pack"
[[ -s "$pack" ]] || { echo 'Export produced no resource pack.' >&2; exit 1; }
# Empty working directory and isolated user config prevent fallback to source
# project or mutation of developer settings. The test scripts are external files.
cd "$tmp/isolated"
export HOME="$tmp/isolated" XDG_CONFIG_HOME="$tmp/config" XDG_DATA_HOME="$tmp/data" XDG_CACHE_HOME="$tmp/cache"
run_godot --headless --main-pack "$pack" --script "$ROOT/scripts/check-exported-pack.gd"
grep -Fq 'Exported PCK isolated resource and startup checks passed' "$log" || { echo 'Pack resource checks did not complete.' >&2; exit 1; }
run_godot --headless --main-pack "$pack" --script "$ROOT/mobile/tests/test_frame_monitor.gd"
grep -Fq 'Frame monitor deterministic sampling tests passed' "$log" || { echo 'Packed frame monitor tests did not complete.' >&2; exit 1; }
run_godot --headless --main-pack "$pack" --script "$ROOT/mobile/tests/test_scene.gd"
grep -Fq 'Native scene, GLB, multi-touch and movement tests passed.' "$log" || { echo 'Packed scene tests did not complete.' >&2; exit 1; }
run_godot --headless --main-pack "$pack" --script "$ROOT/mobile/tests/test_camera_collision.gd"
grep -Fq 'Spring-arm obstacle and recovery physics tests passed' "$log" || { echo 'Packed camera tests did not complete.' >&2; exit 1; }
run_godot --headless --main-pack "$pack" --script "$ROOT/mobile/tests/test_input_pipeline.gd"
grep -Fq 'SceneTree multi-touch input pipeline passed.' "$log" || { echo 'Packed input tests did not complete.' >&2; exit 1; }
run_godot --headless --main-pack "$pack" --script "$ROOT/mobile/tests/test_safe_layout.gd"
grep -Fq 'Pause safe-area layout and scaled touch tests passed.' "$log" || { echo 'Packed safe-area layout tests did not complete.' >&2; exit 1; }
printf 'Isolated Android-preset resource pack smoke passed; no APK was built.\n'
