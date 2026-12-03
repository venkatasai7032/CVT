#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
"$ROOT/scripts/ci-run-annotated.sh" bash -c 'echo passing' > "$tmp/pass"
if grep -q '^::error::' "$tmp/pass"; then echo 'FAIL: passing command annotated' >&2; exit 1; fi
if "$ROOT/scripts/ci-run-annotated.sh" bash -c 'echo "FAIL: 50% expected"; exit 7' > "$tmp/fail"; then
  echo 'FAIL: failing command accepted' >&2; exit 1
fi
grep -Fxq '::error::FAIL: 50%25 expected' "$tmp/fail"
if "$ROOT/scripts/ci-run-annotated.sh" bash -c 'echo no-marker; exit 4' > "$tmp/fallback"; then
  echo 'FAIL: no-marker failing command accepted' >&2; exit 1
fi
grep -Fxq '::error::no-marker' "$tmp/fallback"
printf 'CI failure-annotation wiring passed (stub commands).\n'
