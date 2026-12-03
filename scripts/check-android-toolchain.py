#!/usr/bin/env python3
"""Linux-oriented, read-only dependency check; does not build or install an APK."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys


def executable(path: Path) -> bool:
    return path.is_file() and os.access(path, os.X_OK)


def version(command: list[str]) -> str:
    try:
        completed = subprocess.run(command, text=True, stdout=subprocess.PIPE,
                                   stderr=subprocess.STDOUT, timeout=15, check=False)
        if completed.returncode != 0:
            return ""
        return completed.stdout.strip().splitlines()[0] if completed.stdout.strip() else ""
    except (OSError, subprocess.TimeoutExpired):
        return ""


def inspect(environ: dict[str, str]) -> list[dict[str, str | bool]]:
    results: list[dict[str, str | bool]] = []

    def add(name: str, ok: bool, detail: str) -> None:
        results.append({"check": name, "ok": ok, "detail": detail})

    godot_name = environ.get("GODOT_BIN") or "godot"
    godot = shutil.which(godot_name, path=environ.get("PATH"))
    godot_version = version([godot, "--version"]) if godot else ""
    add("godot", godot_version.startswith("4.4.1."),
        godot_version or "Godot 4.4.1 not found; set GODOT_BIN")

    java_home = environ.get("JAVA_HOME", "")
    java = Path(java_home, "bin", "java") if java_home else None
    javac = Path(java_home, "bin", "javac") if java_home else None
    keytool = Path(java_home, "bin", "keytool") if java_home else None
    java_version = version([str(java), "-version"]) if java and executable(java) else ""
    match = re.search(r'version\s+"(\d+)(?:\.|"|\+)', java_version)
    java_ok = bool(match and match.group(1) == "17" and javac and executable(javac)
                   and keytool and executable(keytool))
    add("jdk", java_ok, java_version if java_ok else
        "Set JAVA_HOME to a full JDK 17 with java, javac and keytool")

    sdk_value = environ.get("ANDROID_SDK_ROOT") or environ.get("ANDROID_HOME") or ""
    sdk = Path(sdk_value) if sdk_value else None
    adb = sdk / "platform-tools" / "adb" if sdk else None
    add("platform_tools", bool(adb and executable(adb)),
        "SDK platform-tools/adb found" if adb and executable(adb) else
        "Set ANDROID_SDK_ROOT or ANDROID_HOME to an SDK with platform-tools/adb")

    override = environ.get("APKSIGNER_BIN", "")
    signer = Path(override) if override else None
    if signer is None and sdk and (sdk / "build-tools").is_dir():
        signer = next((candidate for candidate in sorted((sdk / "build-tools").glob("*/apksigner"), reverse=True)
                       if executable(candidate)), None)
    add("apksigner", bool(signer and executable(signer)),
        "Android build-tools apksigner found" if signer and executable(signer) else
        "Install Android build-tools or set APKSIGNER_BIN")

    # This is the Linux Godot editor default, not a custom preset/template path.
    explicit_templates = environ.get("GODOT_TEMPLATES_DIR", "")
    if explicit_templates:
        templates = Path(explicit_templates)
    else:
        data_home = Path(environ.get("XDG_DATA_HOME") or str(Path(environ.get("HOME", "~")).expanduser() / ".local" / "share"))
        templates = data_home / "godot" / "export_templates" / "4.4.1.stable"
    debug_template = templates / "android_debug.apk"
    add("debug_template", debug_template.is_file() and debug_template.stat().st_size > 0,
        "Android debug template present" if debug_template.is_file() and debug_template.stat().st_size > 0 else
        "Install matching Godot 4.4.1 Android export template (or set GODOT_TEMPLATES_DIR for this check)")
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="output machine-readable check results")
    args = parser.parse_args()
    results = inspect(dict(os.environ))
    note = ("Read-only dependency check only: configure Godot Editor Settings and a debug keystore separately. "
            "It does not verify template contents, export, sign, install, rendering or device behavior.")
    if args.json:
        print(json.dumps({"checks": results, "note": note}, indent=2))
    else:
        for result in results:
            print(f"{'OK' if result['ok'] else 'MISSING'} {result['check']}: {result['detail']}")
        print(note)
    return 0 if all(result["ok"] for result in results) else 1


if __name__ == "__main__":
    sys.exit(main())
