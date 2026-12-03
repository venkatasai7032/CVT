#!/usr/bin/env bash
# Shared log policy for headless import, tests and export. Godot can log an
# error while exiting zero. These two exact messages are expected from the
# custom renderer/fontconfig-free sandbox build; they do not validate graphics.
godot_log_is_clean() {
  local log="$1"
  if grep -E 'SCRIPT ERROR:|Parse Error:|^ERROR:' "$log" | \
     grep -Ev '^ERROR: No renderers available\.$|^ERROR: Godot was compiled without fontconfig, system font support is disabled\.$' >/dev/null; then
    echo 'Godot logged an error; see the output above.' >&2
    return 1
  fi
}
