#!/usr/bin/env bash
# Integration test with real tools and a disposable fixture; never installs an APK.
# APK_TEST_FIXTURE must be a throwaway APK, not the built game or a release APK.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
: "${JAVA_HOME:?Set JAVA_HOME to a Java installation with keytool}"
: "${APKSIGNER_BIN:?Set APKSIGNER_BIN to Android apksigner}"
: "${APK_TEST_FIXTURE:?Set APK_TEST_FIXTURE to a throwaway valid APK fixture}"
if [[ ! -x "$JAVA_HOME/bin/keytool" || ! -x "$APKSIGNER_BIN" || ! -s "$APK_TEST_FIXTURE" ]]; then
  echo "keytool, apksigner or fixture is missing." >&2
  exit 1
fi
command -v python3 >/dev/null
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
# Test-only key/password; never use this for an app release.
"$JAVA_HOME/bin/keytool" -genkeypair -keystore "$work/test.keystore" \
  -storepass testpass -keypass testpass -alias test -keyalg RSA -keysize 2048 \
  -validity 2 -dname 'CN=Disposable Test,O=Test,C=US' >/dev/null 2>&1
"$APKSIGNER_BIN" sign --ks "$work/test.keystore" --ks-pass pass:testpass \
  --ks-key-alias test --v4-signing-enabled false --out "$work/signed.apk" "$APK_TEST_FIXTURE"
"$ROOT/scripts/verify-android-debug.sh" "$work/signed.apk"
# Repackage and change one non-signature member; v1 hashes and the v2 block no
# longer match. This is intentionally not a usable or installable game build.
python3 - "$work/signed.apk" "$work/tampered.apk" <<'PY'
import sys
from zipfile import ZipFile
changed = False
with ZipFile(sys.argv[1]) as source, ZipFile(sys.argv[2], 'w') as target:
    for item in source.infolist():
        data = source.read(item)
        if not changed and not item.is_dir() and not item.filename.upper().startswith('META-INF/'):
            data += b'\x00tampered'
            changed = True
        target.writestr(item, data)
if not changed:
    raise SystemExit('Fixture has no testable ZIP member')
PY
if "$ROOT/scripts/verify-android-debug.sh" "$work/tampered.apk" >"$work/tampered.log" 2>&1; then
  echo "FAIL: tampered APK was accepted" >&2
  exit 1
fi
printf 'Real signing/verification integration passed on a disposable fixture; no app was exported or installed.\n'
