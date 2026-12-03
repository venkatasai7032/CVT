#!/usr/bin/env bash
# Godot can log an error while exiting zero. Keep failures strict except for
# two exact sandbox messages and one known dummy-renderer issue during a
# headless *import*, matched together with its exact source location.
godot_log_is_clean() {
  local log="$1" mode="${2:-strict}"
  if awk -v mode="$mode" '
    function error_line(s) {
      return s ~ /SCRIPT ERROR:|Parse Error:|^ERROR:/ &&
        s != "ERROR: No renderers available." &&
        s != "ERROR: Godot was compiled without fontconfig, system font support is disabled."
    }
    {
      if (mode == "headless-import" && $0 == "ERROR: Parameter \"t\" is null.") {
        original = $0
        if (getline following > 0) {
          if (following == "   at: texture_2d_get (servers/rendering/dummy/storage/texture_storage.h:107)") next
          print original
          if (error_line(following)) print following
          next
        }
        print original
        next
      }
      if (error_line($0)) print
    }
  ' "$log" | grep -q .; then
    echo 'Godot logged an error; see the output above.' >&2
    return 1
  fi
}
