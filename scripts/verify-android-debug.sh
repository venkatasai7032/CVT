#!/usr/bin/env bash
# Verify an exported APK's cryptographic signature with Android SDK build-tools.
set -euo pipefail
if [[ $# != 1 || ! -s "$1" ]]; then
  echo "Usage: $0 path/to/nonempty.apk" >&2
  exit 1
fi
apk="$1"
signer="${APKSIGNER_BIN:-}"
if [[ -z "$signer" ]]; then
  sdk="${ANDROID_SDK_ROOT:-${ANDROID_HOME:-}}"
  if [[ -n "$sdk" && -d "$sdk/build-tools" ]]; then
    # Choose an installed build-tools signer; APKSIGNER_BIN can override this.
    while IFS= read -r candidate; do
      if [[ -x "$candidate" ]]; then signer="$candidate"; break; fi
    done < <(find "$sdk/build-tools" -mindepth 2 -maxdepth 2 \( -type f -o -type l \) -name apksigner -print | sort -r)
  fi
fi
if [[ -z "$signer" || ! -x "$signer" ]]; then
  echo "Android apksigner not found. Set APKSIGNER_BIN or ANDROID_SDK_ROOT/ANDROID_HOME." >&2
  exit 1
fi
if ! "$signer" verify "$apk"; then
  echo "APK signature verification failed; do not install this file." >&2
  exit 1
fi
printf 'APK signature verified: %s\n' "$apk"
