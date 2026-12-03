#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
GODOT_BIN="${GODOT_BIN:-godot}"
source "$ROOT/scripts/godot-log-check.sh"
if ! command -v "$GODOT_BIN" >/dev/null 2>&1; then
  echo "Godot executable not found. Set GODOT_BIN to Godot 4.4.1." >&2
  exit 1
fi
version="$("$GODOT_BIN" --version)"
if [[ "$version" != 4.4.1.* ]]; then
  echo "Expected Godot 4.4.1, got: $version" >&2
  exit 1
fi
log="$(mktemp)"
trap 'rm -f "$log"' EXIT
run_godot() {
  if ! "$GODOT_BIN" "$@" 2>&1 | tee "$log"; then
    return 1
  fi
  local mode=strict arg
  for arg in "$@"; do
    if [[ "$arg" == --import ]]; then mode=headless-import; fi
  done
  godot_log_is_clean "$log" "$mode"
}
run_godot --headless --editor --path "$ROOT/mobile" --import
run_script() {
  local script="$1"
  run_godot --headless --path "$ROOT/mobile" --script "res://tests/$script"
  if ! grep -Fxq "VP_TEST_PASS:$script" "$log"; then
    echo "Test did not emit its completion marker: $script" >&2
    return 1
  fi
}
run_script test_input.gd
run_script test_settings.gd
run_script test_frame_monitor.gd
run_script test_frame_monitor_ui.gd
run_script test_android_config.gd
run_script test_city_details.gd
run_script test_scene.gd
run_script test_camera_collision.gd
run_script test_input_pipeline.gd
run_script test_window_input.gd
run_script test_ui_input.gd
run_script test_safe_layout.gd

# Smoke the configured main scene through the normal game startup path.
run_godot --headless --path "$ROOT/mobile" --quit-after 15
printf "Headless main-scene startup smoke passed.\n"
