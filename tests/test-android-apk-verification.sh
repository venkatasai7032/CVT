#!/usr/bin/env bash
# Unit-test shell wiring with a stub; this is not a real APK/signature test.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
mkdir -p "$tmp/sdk/build-tools/33.0.0" "$tmp/sdk/build-tools/34.0.0"
cat > "$tmp/sdk/build-tools/34.0.0/apksigner" <<'STUB'
#!/usr/bin/env bash
[[ "$1" == verify && -s "$2" ]] || exit 2
[[ "${STUB_REJECT:-0}" == 0 ]] || exit 1
printf 'called\n' > "$STUB_MARKER"
STUB
chmod +x "$tmp/sdk/build-tools/34.0.0/apksigner"
printf 'not a real apk\n' > "$tmp/example.apk"
export STUB_MARKER="$tmp/marker"
unset APKSIGNER_BIN ANDROID_HOME
export ANDROID_SDK_ROOT="$tmp/sdk"
"$ROOT/scripts/verify-android-debug.sh" "$tmp/example.apk"
[[ -f "$tmp/marker" ]]
rm "$tmp/marker"
# An SDK may provide apksigner via a symlink rather than a regular file.
mv "$tmp/sdk/build-tools/34.0.0/apksigner" "$tmp/signer-target"
ln -s "$tmp/signer-target" "$tmp/sdk/build-tools/34.0.0/apksigner"
"$ROOT/scripts/verify-android-debug.sh" "$tmp/example.apk"
[[ -f "$tmp/marker" ]]
rm "$tmp/marker"
APKSIGNER_BIN="$tmp/sdk/build-tools/34.0.0/apksigner" "$ROOT/scripts/verify-android-debug.sh" "$tmp/example.apk"
[[ -f "$tmp/marker" ]]
if STUB_REJECT=1 "$ROOT/scripts/verify-android-debug.sh" "$tmp/example.apk" >/dev/null 2>&1; then
  echo 'FAIL: rejected signature accepted' >&2; exit 1
fi
if APKSIGNER_BIN="$tmp/missing" "$ROOT/scripts/verify-android-debug.sh" "$tmp/example.apk" >/dev/null 2>&1; then
  echo 'FAIL: missing apksigner accepted' >&2; exit 1
fi
if "$ROOT/scripts/verify-android-debug.sh" "$tmp/missing.apk" >/dev/null 2>&1; then
  echo 'FAIL: missing APK accepted' >&2; exit 1
fi
# Exercise the export wrapper in a disposable project copy with fake tools.
mkdir -p "$tmp/project/scripts" "$tmp/project/mobile"
cp "$ROOT/scripts/"{export-android-debug.sh,verify-android-debug.sh,test-mobile.sh,godot-log-check.sh} "$tmp/project/scripts/"
cat > "$tmp/fake-godot" <<'STUB'
#!/usr/bin/env bash
if [[ "${1:-}" == --version ]]; then echo '4.4.1.stable.stub'; exit 0; fi
[[ "${TEST_FAIL:-0}" == 0 ]] || exit 1
if [[ "${KNOWN_HEADLESS_ERRORS:-0}" == 1 ]]; then
  echo 'ERROR: No renderers available.'
  echo 'ERROR: Godot was compiled without fontconfig, system font support is disabled.'
fi
for arg in "$@"; do
  if [[ "$arg" == --export-debug ]]; then
    [[ "${EXPORT_FAIL:-0}" == 0 ]] || exit 1
    [[ "${EXPORT_LOG_ERROR:-0}" == 0 ]] || echo 'ERROR: export resource failed'
    printf 'not a real apk\n' > "${@: -1}"
    exit 0
  fi
  if [[ "$arg" == --import && "${DUMMY_TEXTURE_IMPORT:-0}" == 1 ]]; then
    echo 'ERROR: Parameter "t" is null.'
    echo '   at: texture_2d_get (servers/rendering/dummy/storage/texture_storage.h:107)'
  fi
  if [[ "$arg" == --import && "${DUMMY_TEXTURE_WRONG_SOURCE:-0}" == 1 ]]; then
    echo 'ERROR: Parameter "t" is null.'
    echo '   at: other_source (other.cpp:107)'
  fi
  if [[ "$arg" == res://tests/*.gd && "${DUMMY_TEXTURE_DURING_TEST:-0}" == 1 ]]; then
    echo 'ERROR: Parameter "t" is null.'
    echo '   at: texture_2d_get (servers/rendering/dummy/storage/texture_storage.h:107)'
  fi
  if [[ "$arg" == --import && "${IMPORT_LOG_ERROR:-0}" == 1 ]]; then
    echo 'ERROR: project resource failed'
  fi
  if [[ "$arg" == --import && "${IMPORT_SCRIPT_ERROR:-0}" == 1 ]]; then
    echo 'SCRIPT ERROR: invalid code'
  fi
  if [[ "$arg" == --import && "${IMPORT_LOOKALIKE:-0}" == 1 ]]; then
    echo 'ERROR: No renderers available. Additional failure'
  fi
  if [[ "$arg" == res://tests/*.gd && "${NO_TEST_MARKER:-0}" == 0 && "${arg##*/}" != "${NO_MARKER_FOR:-}" ]]; then
    echo "VP_TEST_PASS:${arg##*/}"
  fi
done
STUB
chmod +x "$tmp/fake-godot"
export GODOT_BIN="$tmp/fake-godot"
"$tmp/project/scripts/export-android-debug.sh" >/dev/null
[[ -s "$tmp/project/mobile/export/vice-patrol-debug.apk" ]]
if TEST_FAIL=1 "$tmp/project/scripts/export-android-debug.sh" >/dev/null 2>&1; then
  echo 'FAIL: failed prerequisite tests accepted' >&2; exit 1
fi
[[ ! -e "$tmp/project/mobile/export/vice-patrol-debug.apk" ]]
"$tmp/project/scripts/export-android-debug.sh" >/dev/null
if STUB_REJECT=1 "$tmp/project/scripts/export-android-debug.sh" >/dev/null 2>&1; then
  echo 'FAIL: export accepted rejected signature' >&2; exit 1
fi
[[ ! -e "$tmp/project/mobile/export/vice-patrol-debug.apk" ]]
if EXPORT_FAIL=1 "$tmp/project/scripts/export-android-debug.sh" >/dev/null 2>&1; then
  echo 'FAIL: failed export accepted' >&2; exit 1
fi
[[ ! -e "$tmp/project/mobile/export/vice-patrol-debug.apk" ]]
if IMPORT_LOG_ERROR=1 "$tmp/project/scripts/export-android-debug.sh" >/dev/null 2>&1; then
  echo 'FAIL: zero-exit import with a resource error accepted' >&2; exit 1
fi
[[ ! -e "$tmp/project/mobile/export/vice-patrol-debug.apk" ]]
if IMPORT_SCRIPT_ERROR=1 "$tmp/project/scripts/export-android-debug.sh" >/dev/null 2>&1; then
  echo 'FAIL: zero-exit import with a script error accepted' >&2; exit 1
fi
if IMPORT_LOOKALIKE=1 "$tmp/project/scripts/export-android-debug.sh" >/dev/null 2>&1; then
  echo 'FAIL: an unknown error resembling a headless warning was accepted' >&2; exit 1
fi
DUMMY_TEXTURE_IMPORT=1 "$tmp/project/scripts/export-android-debug.sh" >/dev/null
if DUMMY_TEXTURE_WRONG_SOURCE=1 "$tmp/project/scripts/export-android-debug.sh" >/dev/null 2>&1; then
  echo 'FAIL: texture error from a different source was accepted' >&2; exit 1
fi
if DUMMY_TEXTURE_DURING_TEST=1 "$tmp/project/scripts/export-android-debug.sh" >/dev/null 2>&1; then
  echo 'FAIL: texture error outside import was accepted' >&2; exit 1
fi
KNOWN_HEADLESS_ERRORS=1 "$tmp/project/scripts/export-android-debug.sh" >/dev/null
[[ -s "$tmp/project/mobile/export/vice-patrol-debug.apk" ]]
if NO_TEST_MARKER=1 "$tmp/project/scripts/export-android-debug.sh" >/dev/null 2>&1; then
  echo 'FAIL: zero-exit test without completion marker accepted' >&2; exit 1
fi
[[ ! -e "$tmp/project/mobile/export/vice-patrol-debug.apk" ]]
if NO_MARKER_FOR=test_input_pipeline.gd "$tmp/project/scripts/export-android-debug.sh" >/dev/null 2>&1; then
  echo 'FAIL: a later missing completion marker was accepted' >&2; exit 1
fi
[[ ! -e "$tmp/project/mobile/export/vice-patrol-debug.apk" ]]
if EXPORT_LOG_ERROR=1 "$tmp/project/scripts/export-android-debug.sh" >/dev/null 2>&1; then
  echo 'FAIL: zero-exit export with a resource error accepted' >&2; exit 1
fi
[[ ! -e "$tmp/project/mobile/export/vice-patrol-debug.apk" ]]
if find "$tmp/project/mobile/export" -mindepth 1 -print -quit | grep -q .; then
  echo 'FAIL: temporary APK files were not cleaned' >&2; exit 1
fi
printf 'APK verifier and export shell wiring tests passed (stub tools).\n'
