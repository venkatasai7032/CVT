#!/usr/bin/env bash
# For NON-SECRET CI test commands only: expose concise failure diagnostics as
# GitHub annotations when runner logs cannot be retrieved. Never use for a
# command that could print credentials or other sensitive data.
set -uo pipefail
if (($# == 0)); then
  echo 'Usage: ci-run-annotated.sh command [args...]' >&2
  exit 2
fi
log="$(mktemp)"
trap 'rm -f "$log"' EXIT
"$@" 2>&1 | tee "$log"
results=("${PIPESTATUS[@]}")
status="${results[0]}"
if (( status == 0 && results[1] != 0 )); then status="${results[1]}"; fi
if (( status != 0 )); then
  # Prefer actual failure lines to unrelated informational output. The final
  # lines are still exposed when a tool exits without emitting such a marker.
  lines="$(grep -E -A1 'FAIL:|SCRIPT ERROR:|Parse Error:|^ERROR:|Godot logged an error|Test did not emit' "$log" | grep -v '^--$' | tail -30 || true)"
  if [[ -z "$lines" ]]; then lines="$(tail -n 10 "$log")"; fi
  while IFS= read -r line; do
    [[ -n "$line" ]] || continue
    line="${line//'%'/'%25'}"
    line="${line//$'\r'/'%0D'}"
    printf '::error::%s\n' "$line"
  done <<< "$lines"
fi
exit "$status"
