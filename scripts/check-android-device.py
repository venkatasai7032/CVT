#!/usr/bin/env python3
"""Read-only Android device readiness check; never installs, starts or modifies an app."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import selectors
import shlex
from pathlib import Path
import shutil
import subprocess
import sys
import time

PACKAGE = "org.vicepatrol.mobile"
MAX_APK_BYTES = 2 * 1024 * 1024 * 1024
APK_TIMEOUT_SECONDS = 120
# The common internal-storage layout; reject unexpected paths rather than
# interpolating unchecked device output into Android's remote shell.
INTERNAL_BASE_APK = re.compile(r"^/data/app/(?:[A-Za-z0-9_~.=+-]+/)+base\.apk$")
SDK_PATTERN = re.compile(r"[0-9]{1,3}")
ABI_PATTERN = re.compile(r"[A-Za-z0-9_-]{1,32}")
WM_SIZE_PATTERN = re.compile(r"(Physical|Override) size: ([1-9][0-9]{0,4})x([1-9][0-9]{0,4})")
WM_DENSITY_PATTERN = re.compile(r"(Physical|Override) density: ([1-9][0-9]{0,4})")


def parse_wm_geometry(output: str) -> dict[str, str]:
    # `wm size` and `wm density` are read-only, but their output is still
    # bounded and parsed strictly before it is included in a report.
    geometry = {}
    for line in output.splitlines():
        size = WM_SIZE_PATTERN.fullmatch(line.strip())
        if size:
            geometry[size.group(1).lower() + "_size"] = f"{size.group(2)}x{size.group(3)}"
            continue
        density = WM_DENSITY_PATTERN.fullmatch(line.strip())
        if density:
            geometry[density.group(1).lower() + "_density"] = density.group(2)
    return geometry


def source_commit() -> str:
    try:
        result = subprocess.run(
            ["git", "-C", str(Path(__file__).resolve().parents[1]), "rev-parse", "HEAD"],
            text=True, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            timeout=10, check=False)
        value = result.stdout.strip()
        if result.returncode == 0 and re.fullmatch(r"[0-9a-f]{40}", value):
            return value
    except (OSError, subprocess.TimeoutExpired):
        pass
    return "UNKNOWN"


def markdown_value(value: object) -> str:
    text = "".join(c for c in str(value) if 32 <= ord(c) < 127)
    return text.replace("|", "\\|")[:160] or "NOT RUN"


def render_identity_markdown(report: dict, commit: str) -> str:
    # This is an identity aid only. It deliberately does not fill any
    # functional, visual, thermal or frame-pacing result.
    def field(key: str) -> str:
        return markdown_value(report[key]) if key in report else "NOT RUN"

    lines = [
        "# Phase 1 physical-device identity (generated)",
        "",
        "**Identity only: all functional and sustained-session checks remain NOT RUN.**",
        "",
        f"- Source commit: {markdown_value(commit)}",
        f"- CI run: NOT RUN",
        f"- APK SHA-256: {field('apk_sha256')}",
        f"- Installed base APK matches: {field('apk_match') if 'apk_match' in report else 'NOT RUN'}",
        f"- Phone manufacturer / model: {field('manufacturer')} / {field('model')}",
        f"- Android version / SDK / ABI: {field('android_version')} / {field('sdk')} / {field('abi')}",
        f"- Screen physical size / density: {field('screen_physical_size')} / {field('screen_physical_density')}",
        f"- Screen override size / density: {field('screen_override_size')} / {field('screen_override_density')}",
        f"- ADB readiness: {field('status')}",
        "- Cutout, navigation mode, GPU and refresh rate: NOT RUN (record manually)",
        "- Tester / date / room conditions / power mode: NOT RUN",
        "",
        "Use this with `docs/PHASE1_DEVICE_TEST.md`; it is not physical test evidence by itself.",
        "",
    ]
    return "\n".join(lines)


def local_apk_digest(path: str) -> str:
    digest = hashlib.sha256()
    size = 0
    with open(path, "rb") as apk:
        while chunk := apk.read(1024 * 1024):
            size += len(chunk)
            if size > MAX_APK_BYTES:
                raise ValueError("APK is too large to compare")
            digest.update(chunk)
    if size == 0:
        raise ValueError("APK is empty")
    return digest.hexdigest()


def installed_apk_digest(adb: str, serial: str, path: str) -> str:
    # adb exec-out concatenates command arguments for a remote shell; quote
    # even after checking the allowlisted path. No APK bytes are saved locally.
    cmd = [adb, "-s", serial, "exec-out", "cat", shlex.quote(path)]
    digest = hashlib.sha256()
    size = 0
    deadline = time.monotonic() + APK_TIMEOUT_SECONDS
    with subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as process:
        try:
            assert process.stdout is not None
            with selectors.DefaultSelector() as selector:
                selector.register(process.stdout, selectors.EVENT_READ)
                while True:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0 or not selector.select(remaining):
                        raise TimeoutError("ADB read timed out")
                    chunk = os.read(process.stdout.fileno(), 1024 * 1024)
                    if not chunk:
                        break
                    size += len(chunk)
                    if size > MAX_APK_BYTES:
                        raise ValueError("Installed APK is too large")
                    digest.update(chunk)
            remaining = max(0.001, deadline - time.monotonic())
            if process.wait(timeout=remaining) != 0 or size == 0:
                raise ValueError("ADB could not read the installed APK")
        except BaseException:
            process.kill()
            process.wait()
            raise
    return digest.hexdigest()


def find_adb(env: dict[str, str]) -> str | None:
    if env.get("ADB_BIN"):
        return shutil.which(env["ADB_BIN"], path=env.get("PATH"))
    sdk = env.get("ANDROID_SDK_ROOT") or env.get("ANDROID_HOME")
    if sdk:
        candidate = Path(sdk) / "platform-tools" / "adb"
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return str(candidate)
    return shutil.which("adb", path=env.get("PATH"))


def run(args: list[str]) -> tuple[int, str]:
    try:
        p = subprocess.run(args, text=True, stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, timeout=20, check=False)
        return p.returncode, p.stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return 1, ""


def inspect(env: dict[str, str], compare_apk: str | None = None) -> dict:
    report = {"ready": False, "status": "", "note": (
        "Read-only check only; no APK is installed or launched. ADB may start its local server. "
        "This does not verify controls, graphics, performance or the identity of an installed build.")}
    adb = find_adb(env)
    if not adb:
        report["status"] = "ADB executable not found; set ADB_BIN or configure Android SDK platform-tools."
        return report
    code, output = run([adb, "devices"])
    if code:
        report["status"] = "Unable to query the ADB device list."
        return report
    devices = []
    for line in output.splitlines():
        fields = line.split()
        if len(fields) >= 2 and fields[0] != "List" and fields[1] in {"device", "offline", "unauthorized"}:
            devices.append((fields[0], fields[1]))
    report["device_count"] = len(devices)
    report["authorized_count"] = sum(state == "device" for _, state in devices)
    requested = env.get("ANDROID_SERIAL", "")
    if requested:
        matching = [state for serial, state in devices if serial == requested]
        if not matching:
            report["status"] = "The selected ANDROID_SERIAL is not connected."
            return report
        if matching[0] != "device":
            report["status"] = "The selected device is offline or awaiting USB debugging authorization."
            return report
        serial = requested
    else:
        online = [serial for serial, state in devices if state == "device"]
        if not online:
            report["status"] = ("No authorized Android device found; check USB debugging and authorization."
                                if devices else "No Android device connected to ADB.")
            return report
        if len(online) != 1:
            report["status"] = "Multiple authorized devices found; set ANDROID_SERIAL to select one."
            return report
        serial = online[0]

    # Only a small set of nonsensitive device properties, no logcat or serial.
    for key, prop in (("manufacturer", "ro.product.manufacturer"),
                      ("model", "ro.product.model"), ("android_version", "ro.build.version.release")):
        code, value = run([adb, "-s", serial, "shell", "getprop", prop])
        if code:
            report["status"] = "Device properties could not be read; check the ADB connection."
            return report
        report[key] = value[:120]
    # Optional identity fields support the physical test record. Missing or
    # malformed values stay absent rather than failing an otherwise usable
    # read-only check. Never include the device serial in the report.
    for key, prop, pattern in (
            ("sdk", "ro.build.version.sdk", SDK_PATTERN),
            ("abi", "ro.product.cpu.abi", ABI_PATTERN)):
        code, value = run([adb, "-s", serial, "shell", "getprop", prop])
        if code == 0 and pattern.fullmatch(value):
            report[key] = value
    code, qemu = run([adb, "-s", serial, "shell", "getprop", "ro.kernel.qemu"])
    if code == 0 and qemu == "1":
        report["virtual_device"] = True
        report["status"] = "A QEMU emulator was detected; a physical Android phone is required for Phase 1 evidence."
        return report
    for command in (("wm", "size"), ("wm", "density")):
        code, output = run([adb, "-s", serial, "shell", *command])
        if code == 0:
            for key, value in parse_wm_geometry(output).items():
                report[f"screen_{key}"] = value
    code, packages = run([adb, "-s", serial, "shell", "pm", "list", "packages", PACKAGE])
    if code:
        report["status"] = "Unable to query the installed package; check the ADB connection."
        return report
    if f"package:{PACKAGE}" not in packages.splitlines():
        report["status"] = "Vice Patrol debug package was not found on the selected device."
        return report
    if compare_apk is not None:
        # None means inconclusive (unreadable, unsupported, etc.), not mismatch.
        report["apk_match"] = None
        try:
            expected = local_apk_digest(compare_apk)
            report["apk_sha256"] = expected
        except (OSError, ValueError):
            report["status"] = "Local APK could not be read or is empty/too large."
            return report
        code, apk_paths = run([adb, "-s", serial, "shell", "pm", "path", PACKAGE])
        paths = apk_paths.splitlines()
        if code or len(paths) != 1 or not paths[0].startswith("package:"):
            report["status"] = "Unable to compare: installed package path is unavailable or uses multiple APKs."
            return report
        path = paths[0][len("package:"):]
        if not INTERNAL_BASE_APK.fullmatch(path) or any(part in {".", ".."} for part in path.split("/")):
            report["status"] = "Unable to compare: installed APK path is not a supported internal base APK."
            return report
        try:
            actual = installed_apk_digest(adb, serial, path)
        except (OSError, ValueError, TimeoutError, subprocess.TimeoutExpired):
            report["status"] = "Unable to read installed APK through ADB for comparison."
            return report
        if actual != expected:
            report["apk_match"] = False
            report["status"] = "Installed APK does not match the supplied local APK."
            return report
        report["apk_match"] = True
        report["status"] = "Installed base APK matches the supplied local APK; manual testing is still required."
    else:
        report["status"] = "An authorized device has the expected package installed; manual testing is still required."
    report["ready"] = True
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="output a machine-readable report")
    parser.add_argument("--compare-apk", metavar="PATH", help="read and compare installed base APK bytes with a local APK (opt-in)")
    parser.add_argument("--markdown", metavar="PATH", help="write a local identity-only markdown report (functional results stay NOT RUN)")
    parser.add_argument("--force", action="store_true", help="allow --markdown to replace an existing file")
    args = parser.parse_args()
    report = inspect(dict(os.environ), args.compare_apk)
    if args.compare_apk is not None:
        report["note"] = (
            "Read-only byte comparison only; no APK is installed or launched. ADB may start its local server. "
            "A match does not verify signatures, build provenance, controls, graphics or performance.")
    if args.markdown:
        output = Path(args.markdown)
        if output.exists() and not args.force:
            print("Refusing to overwrite an existing report; use --force to replace it.", file=sys.stderr)
            return 2
        try:
            output.write_text(render_identity_markdown(report, source_commit()), encoding="utf-8")
        except OSError:
            print("Unable to write the local markdown report.", file=sys.stderr)
            return 2
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(report["status"])
        if "device_count" in report:
            print(f"Devices: {report['device_count']}; authorized: {report['authorized_count']}")
        for key in ("manufacturer", "model", "android_version", "sdk", "abi",
                    "screen_physical_size", "screen_override_size",
                    "screen_physical_density", "screen_override_density"):
            if key in report:
                print(f"{key}: {report[key]}")
        print(report["note"])
    return 0 if report["ready"] else 1


if __name__ == "__main__":
    sys.exit(main())
