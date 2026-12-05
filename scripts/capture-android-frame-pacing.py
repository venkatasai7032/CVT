#!/usr/bin/env python3
"""Capture a bounded Android framestats snapshot from a physical phone.

Requires a running org.vicepatrol.mobile process. This is read-only: it does
not reset gfxinfo, install, launch or modify the app. The resulting summary is
Android-reported frame timing from a short recent window, not independent
GPU/presentation timing or a complete Phase 1 test.
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import math
import os
from pathlib import Path
import re
import selectors
import shutil
import subprocess
import sys
import tempfile
import time

PACKAGE = "org.vicepatrol.mobile"
MAX_CAPTURE_BYTES = 1024 * 1024
ADB_TIMEOUT_SECONDS = 20
MIN_FRAMES_MAX = 120


def adb_path(environ: dict) -> str | None:
    if environ.get("ADB_BIN"):
        return environ["ADB_BIN"]
    if environ.get("ANDROID_HOME"):
        candidate = Path(environ["ANDROID_HOME"]) / "platform-tools" / "adb"
        if candidate.is_file():
            return str(candidate)
    return shutil.which("adb")


def run_bounded(command: list[str], timeout: int = ADB_TIMEOUT_SECONDS) -> tuple[int, str]:
    # Bound both memory and wall-clock time even if a broken adb keeps its
    # stdout open. The output is collected incrementally, never via an
    # unbounded communicate() buffer.
    process = subprocess.Popen(
        command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL)
    descriptor = process.stdout.fileno()
    os.set_blocking(descriptor, False)
    selector = selectors.DefaultSelector()
    selector.register(descriptor, selectors.EVENT_READ)
    output = bytearray()
    deadline = time.monotonic() + timeout
    try:
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0 or not selector.select(remaining):
                raise subprocess.TimeoutExpired(command, timeout)
            chunk = os.read(descriptor, min(65536, MAX_CAPTURE_BYTES + 1 - len(output)))
            if not chunk:
                break
            output.extend(chunk)
            if len(output) > MAX_CAPTURE_BYTES:
                raise ValueError("ADB output exceeded the capture limit")
        code = process.wait(timeout=max(0.0, deadline - time.monotonic()))
        return code, output.decode("utf-8", errors="replace")
    finally:
        selector.close()
        if process.poll() is None:
            process.kill()
        process.wait()
        process.stdout.close()


def select_physical_device(adb: str) -> str | None:
    code, output = run_bounded([adb, "devices"])
    if code:
        return None
    devices = []
    for line in output.splitlines()[1:]:
        parts = line.split()
        if len(parts) >= 2 and parts[1] == "device":
            devices.append(parts[0])
    requested = os.environ.get("ANDROID_SERIAL")
    if requested:
        if requested not in devices:
            return None
        serial = requested
    elif len(devices) == 1:
        serial = devices[0]
    else:
        return None
    code, qemu = run_bounded([adb, "-s", serial, "shell", "getprop", "ro.kernel.qemu"])
    if code or qemu.strip() == "1":
        return None
    return serial


def nearest_rank(sorted_values: list[float], percentile: int) -> float:
    if not sorted_values:
        return 0.0
    rank = max(1, math.ceil(percentile / 100 * len(sorted_values)))
    return sorted_values[rank - 1]


def parse_framestats(output: str) -> dict:
    """Parse all complete PROFILEDATA blocks, looking columns up by name."""
    durations_ms = []
    flagged = 0
    invalid = 0
    blocks = 0
    in_block = False
    headers: list[str] | None = None
    for line in output.splitlines():
        if line.strip() == "---PROFILEDATA---":
            if in_block:
                in_block = False
                headers = None
            else:
                in_block = True
                headers = None
                blocks += 1
            continue
        if not in_block:
            continue
        if headers is None:
            headers = [field.strip() for field in next(csv.reader([line]))]
            required = {"Flags", "IntendedVsync", "FrameCompleted"}
            if not required.issubset(headers):
                raise ValueError("Framestats header lacks required timing columns")
            continue
        if not line.strip():
            continue
        row = next(csv.reader([line]))
        if len(row) != len(headers):
            invalid += 1
            continue
        values = dict(zip(headers, row))
        try:
            row_flags = int(values["Flags"])
            intended = int(values["IntendedVsync"])
            completed = int(values["FrameCompleted"])
        except (TypeError, ValueError):
            invalid += 1
            continue
        if row_flags != 0:
            flagged += 1
            continue
        duration_ns = completed - intended
        # Reject malformed or nonsensical samples instead of turning them into
        # performance evidence. Normal frame timings are far below this bound.
        if duration_ns < 0 or duration_ns > 60_000_000_000:
            invalid += 1
            continue
        durations_ms.append(duration_ns / 1_000_000)
    if in_block:
        raise ValueError("Framestats ended inside a PROFILEDATA block")
    if blocks == 0:
        raise ValueError("No PROFILEDATA block found; profile the running app first")
    return {
        "durations_ms": durations_ms,
        "flagged_rows": flagged,
        "invalid_rows": invalid,
        "profile_blocks": blocks,
    }


def summarize(parsed: dict) -> dict:
    values = sorted(parsed["durations_ms"])
    return {
        "frames": len(values),
        "flagged_rows": parsed["flagged_rows"],
        "invalid_rows": parsed["invalid_rows"],
        "profile_blocks": parsed["profile_blocks"],
        "p50_ms": round(nearest_rank(values, 50), 3),
        "p90_ms": round(nearest_rank(values, 90), 3),
        "p95_ms": round(nearest_rank(values, 95), 3),
        "p99_ms": round(nearest_rank(values, 99), 3),
        "max_ms": round(values[-1], 3) if values else 0.0,
    }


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


def device_identity(adb: str, serial: str) -> dict:
    result = {}
    for key, prop in (
            ("manufacturer", "ro.product.manufacturer"),
            ("model", "ro.product.model"),
            ("android_version", "ro.build.version.release"),
            ("sdk", "ro.build.version.sdk")):
        code, value = run_bounded([adb, "-s", serial, "shell", "getprop", prop])
        if code:
            raise OSError("Unable to read device identity")
        result[key] = "".join(c for c in value.strip() if 32 <= ord(c) < 127)[:120]
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, metavar="PATH",
                        help="write a sanitized JSON summary (never includes the serial or raw timestamps)")
    parser.add_argument("--force", action="store_true", help="replace an existing output file")
    parser.add_argument("--min-frames", type=int, default=30, metavar="N",
                        help="minimum usable flagged-zero frames required (1-120, default 30)")
    parser.add_argument("--budget-ms", type=float, metavar="MS",
                        help="optional explicit frame budget; records an over-budget count")
    parser.add_argument("--json", action="store_true", help="also print the sanitized summary")
    args = parser.parse_args(argv)
    if not 1 <= args.min_frames <= MIN_FRAMES_MAX:
        parser.error("--min-frames must be between 1 and 120")
    if args.budget_ms is not None and not 1.0 <= args.budget_ms <= 1000.0:
        parser.error("--budget-ms must be between 1 and 1000")
    output = Path(args.output)
    if output.exists() and not args.force:
        print("Refusing to overwrite an existing report; use --force to replace it.", file=sys.stderr)
        return 2
    adb = adb_path(dict(os.environ))
    if not adb:
        print("ADB executable not found; set ADB_BIN or configure Android SDK platform-tools.", file=sys.stderr)
        return 1
    try:
        serial = select_physical_device(adb)
        if serial is None:
            print("Exactly one authorized physical Android device is required (QEMU is rejected).", file=sys.stderr)
            return 1
        code, raw = run_bounded([
            adb, "-s", serial, "shell", "dumpsys", "gfxinfo", PACKAGE, "framestats"])
        if code:
            print("Unable to read Android frame stats; check the ADB connection.", file=sys.stderr)
            return 1
        parsed = parse_framestats(raw)
        summary = summarize(parsed)
        if summary["frames"] < args.min_frames:
            print(f"Insufficient usable frames: {summary['frames']} < {args.min_frames}.", file=sys.stderr)
            return 1
        report = {
            "source_commit": source_commit(),
            "captured_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "package": PACKAGE,
            "device": device_identity(adb, serial),
            "minimum_frames_required": args.min_frames,
            "frame_timing": summary,
            "scope": ("Read-only Android gfxinfo framestats snapshot of recent frames; "
                      "FrameCompleted minus IntendedVsync with non-zero Flags excluded. "
                      "Not independent GPU/presentation timing, a sustained session, or a phase gate."),
        }
        if args.budget_ms is not None:
            report["budget"] = {
                "budget_ms": args.budget_ms,
                "over_budget_frames": sum(
                    value > args.budget_ms for value in parsed["durations_ms"]),
                "note": "The tester must choose a budget appropriate for the phone and refresh rate.",
            }
        encoded = json.dumps(report, indent=2, sort_keys=True) + "\n"
        # Atomic replacement avoids leaving a partial report if writing fails.
        output.parent.mkdir(parents=True, exist_ok=True)
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(
                    "w", encoding="utf-8", dir=output.parent,
                    prefix=output.name + ".", delete=False) as handle:
                temporary = Path(handle.name)
                handle.write(encoded)
            os.replace(temporary, output)
            temporary = None
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        print(f"Frame-pacing capture failed: {error}", file=sys.stderr)
        return 1
    print(f"Captured {summary['frames']} usable frames into {output}.")
    if args.json:
        print(encoded, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())