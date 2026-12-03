#!/usr/bin/env python3
"""Optional structural checks for this project's Godot 4.4.1 Android debug APK.

Not signature verification, package authentication, installation or device testing.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import zipfile

PACKAGE = "org.vicepatrol.mobile"
ELF_MACHINES = {"arm64-v8a": 183, "x86_64": 62}


def find_aapt2(env: dict[str, str]) -> str | None:
    if env.get("AAPT2_BIN"):
        return shutil.which(env["AAPT2_BIN"], path=env.get("PATH"))
    sdk = env.get("ANDROID_SDK_ROOT") or env.get("ANDROID_HOME")
    if sdk:
        candidates = sorted((Path(sdk) / "build-tools").glob("*/aapt2"), reverse=True)
        for candidate in candidates:
            if candidate.is_file() and os.access(candidate, os.X_OK):
                return str(candidate)
    return shutil.which("aapt2", path=env.get("PATH"))


def inspect(apk: Path, aapt2: str) -> dict:
    checks: list[dict] = []
    def add(name: str, ok: bool, detail: str) -> None:
        checks.append({"check": name, "ok": ok, "detail": detail})

    try:
        result = subprocess.run([aapt2, "dump", "badging", str(apk)], text=True,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                timeout=30, check=False)
        lines = result.stdout.splitlines()
        package_lines = [line for line in lines if line.startswith("package: ")]
        match = re.match(r"^package: name='([^']+)'(?:\s|$)", package_lines[0]) if len(package_lines) == 1 else None
        package = match.group(1) if match else ""
        add("package_id", result.returncode == 0 and package == PACKAGE,
            f"Manifest package: {package}" if package else "Unable to read manifest package with aapt2")
        debuggable = "application-debuggable" in lines if result.returncode == 0 else None
    except (OSError, subprocess.TimeoutExpired):
        add("package_id", False, "Unable to run aapt2 on this file")
        debuggable = None

    try:
        with zipfile.ZipFile(apk) as archive:
            infos = archive.infolist()
            entries: dict[str, list[zipfile.ZipInfo]] = {}
            for info in infos:
                entries.setdefault(info.filename, []).append(info)

            def unique_nonempty(name: str) -> bool:
                values = entries.get(name, [])
                return len(values) == 1 and values[0].file_size > 0 and not values[0].is_dir()

            for name in ("AndroidManifest.xml", "classes.dex", "assets/project.binary"):
                add(name, unique_nonempty(name), "Exactly one non-empty entry required")
            for abi, machine in ELF_MACHINES.items():
                name = f"lib/{abi}/libgodot_android.so"
                ok = unique_nonempty(name)
                if ok:
                    with archive.open(entries[name][0]) as entry:
                        header = entry.read(20)
                    ok = (len(header) == 20 and header[:4] == b"\x7fELF" and
                          header[4] == 2 and header[5] == 1 and
                          struct.unpack_from("<H", header, 18)[0] == machine)
                add(abi, ok, "Expected non-empty 64-bit little-endian Godot ELF with matching machine type")
    except (OSError, zipfile.BadZipFile, RuntimeError, EOFError, NotImplementedError, ValueError):
        add("zip", False, "APK could not be inspected as a ZIP archive")
    return {"ok": all(item["ok"] for item in checks), "checks": checks,
            "manifest_debuggable": debuggable,
            "note": ("Structural/manifest checks only, not signature verification or proof of game provenance, "
                     "compatibility, installation, rendering or device performance.")}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("apk", type=Path)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    aapt2 = find_aapt2(dict(os.environ))
    if not aapt2:
        print("aapt2 not found; set AAPT2_BIN or ANDROID_SDK_ROOT/ANDROID_HOME.", file=sys.stderr)
        return 1
    report = inspect(args.apk, aapt2)
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        for item in report["checks"]:
            print(f"{'OK' if item['ok'] else 'FAIL'} {item['check']}: {item['detail']}")
        print(f"Manifest debuggable: {report['manifest_debuggable']}")
        print(report["note"])
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
