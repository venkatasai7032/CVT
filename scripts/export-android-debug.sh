#!/usr/bin/env bash
# Export only a verified local debug APK. It is not a release or store submission.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
GODOT_BIN="${GODOT_BIN:-godot}"
source "$ROOT/scripts/godot-log-check.sh"
mkdir -p "$ROOT/mobile/export"
output="$ROOT/mobile/export/vice-patrol-debug.apk"
# Never mistake a previous APK or a failed/unsigned export for a fresh result.
rm -f "$output"
printf 'VP_EXPORT_STAGE=tests\n'
"$ROOT/scripts/test-mobile.sh"
tmpdir="$(mktemp -d "$ROOT/mobile/export/.debug-apk.XXXXXXXX")"
trap 'rm -rf "$tmpdir"' EXIT
candidate="$tmpdir/vice-patrol-debug.apk"
printf 'VP_EXPORT_STAGE=godot-export\n'
"$GODOT_BIN" --headless --path "$ROOT/mobile" --export-debug "Android Debug" "$candidate" 2>&1 | tee "$tmpdir/export.log"
godot_log_is_clean "$tmpdir/export.log"
if [[ ! -s "$candidate" ]]; then
  echo "Export did not produce an APK." >&2
  exit 1
fi
printf 'VP_EXPORT_STAGE=signature-verification\n'
"$ROOT/scripts/verify-android-debug.sh" "$candidate"
mv "$candidate" "$output"
printf 'VP_EXPORT_STAGE=complete\n'
printf 'Verified debug APK: %s\n' "$output"
