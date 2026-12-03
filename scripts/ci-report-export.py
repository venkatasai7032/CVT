#!/usr/bin/env python3
"""Publish redacted CI export diagnostics, without dumping the signing log."""
from __future__ import annotations

import os
from pathlib import Path
import re
import sys

SENSITIVE_NAME = re.compile(r"PASS|TOKEN|SECRET|CREDENTIAL", re.IGNORECASE)
SENSITIVE_LINE = re.compile(r"password|keypass|storepass|ks-pass|key-pass|secret|token|credential", re.IGNORECASE)
MARKER = re.compile(r"^VP_EXPORT_STAGE=(tests|godot-export|signature-verification|complete)$")
RELEVANT = re.compile(
    r'^ERROR:|^SCRIPT ERROR:|^FAIL:|^\s+at:|Parse Error:|'
    r'^No export template found|^Debug keystore not configured|'
    r'^A valid Java SDK path|^Invalid Android SDK path|^Unable to find Android SDK|'
    r'^APK signature verification failed|^Android apksigner not found|'
    r'^Export did not produce an APK|^Godot logged an error|^Test did not emit'
)


def safe_annotations(text: str, env: dict[str, str]) -> list[str]:
    secrets = [value for name, value in env.items() if SENSITIVE_NAME.search(name) and len(value) >= 4]
    stage = "unknown"
    messages = []
    for line in text.splitlines():
        match = MARKER.fullmatch(line)
        if match:
            stage = match.group(1)
        if not RELEVANT.search(line) or SENSITIVE_LINE.search(line):
            continue
        for secret in secrets:
            line = line.replace(secret, "[redacted]")
        # GitHub workflow command escaping; no raw multi-line annotations.
        line = line.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
        messages.append(line[:500])
    return [f"Export stopped during {stage}; details are limited to avoid exposing signing data."] + messages[-20:]


def main() -> int:
    if len(sys.argv) != 2:
        print("Usage: ci-report-export.py export-log", file=sys.stderr)
        return 2
    try:
        text = Path(sys.argv[1]).read_text(encoding="utf-8", errors="replace")
    except OSError:
        print("::error::Export failed; diagnostic log could not be read.")
        return 1
    for message in safe_annotations(text, dict(os.environ)):
        print(f"::error::{message}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
