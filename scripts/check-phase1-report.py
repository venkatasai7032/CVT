#!/usr/bin/env python3
"""Validate a completed Phase 1 physical-device checklist.

This checks completeness only. It cannot observe the phone or turn emulator
results into physical evidence, and it never marks a roadmap phase complete.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import sys

MAX_REPORT_BYTES = 1024 * 1024
FUNCTIONAL_CHECKS = (
    "Install, launch and remain running for 1 minute",
    "Visible scene, character and legible controls; note obvious missing textures, clipping or errors",
    "Drag move, drag look and hold RUN simultaneously; release in different orders",
    "Start joystick at safe-area edges, drag outside, release; motion stops as expected",
    "Pause with another finger held; resume without unintended movement",
    "Android Back button or gesture: pause and resume; repeat",
    "Change sensitivity and invert; restart app and check persistence",
    "Background/foreground during movement and while paused; no stuck touches or drift",
    "Interrupt touch with notification/system UI and return",
    "Rotate to both landscape directions; repeat while paused, check cutout/navigation insets",
    "Walk into a wall and alongside it; check idle/walk/run animation and collision",
    "Camera approaching and leaving wall; look controls and pitch limits",
    "Controls, UI and scene remain visible and usable across tested orientations",
)
SUSTAINED_TIMES = ("1 min", "5 min", "10 min", "15 min")
IDENTITY_FIELDS = (
    "CI run / source commit",
    "APK SHA-256",
    "APK signature checked using Android SDK `apksigner verify`",
    "Phone model / Android version / ABI",
    "Screen size, resolution, refresh rate, cutout and navigation mode",
    "GPU / graphics renderer, if available",
    "Date, approximate room conditions and power mode",
    "Tester / test session notes (no serial numbers or private account data)",
)


def cells(line: str) -> list[str]:
    return [part.strip() for part in line.strip().split("|")[1:-1]]


def parse_table(lines: list[str], section: str) -> dict[str, list[str]]:
    rows = {}
    active = False
    for line in lines:
        if line.startswith("## "):
            active = line.strip() == section
            continue
        if not active or not line.startswith("|"):
            continue
        values = cells(line)
        if not values or values[0] in ("Check", "Time") or set(values[0]) == {"-"}:
            continue
        rows[values[0]] = values[1:]
    return rows


def validate_report(text: str) -> dict:
    lines = text.splitlines()
    identity_missing = []
    identity_failed = []
    for line in lines:
        if not line.startswith("- "):
            continue
        label = line[2:].split(":", 1)[0]
        if label in IDENTITY_FIELDS and "NOT RUN" in line:
            identity_missing.append(label)
        if label in IDENTITY_FIELDS and "FAIL" in line:
            identity_failed.append(label)
    identity_present = {line[2:].split(":", 1)[0] for line in lines
                        if line.startswith("- ")}
    for label in IDENTITY_FIELDS:
        if label not in identity_present and label not in identity_missing:
            identity_missing.append(label)

    functional_rows = parse_table(lines, "## Functional observations")
    functional = []
    for check in FUNCTIONAL_CHECKS:
        result = functional_rows.get(check)
        if not result:
            functional.append({"check": check, "result": "MISSING"})
        else:
            functional.append({"check": check, "result": result[0].upper()})

    sustained_rows = parse_table(lines, "## Sustained-session observations")
    sustained = []
    for observed_at in SUSTAINED_TIMES:
        values = sustained_rows.get(observed_at)
        if values is None:
            sustained.append({"time": observed_at, "result": "MISSING"})
            continue
        unresolved = any("NOT RUN" in value or "FAIL" in value for value in values)
        sustained.append({
            "time": observed_at,
            "result": "UNRESOLVED" if unresolved else "RECORDED",
        })

    notes_missing = []
    for prefix in ("Memory peak and method:",
                   "Device/OS thermal warnings, throttling,"):
        start = text.find(prefix)
        if start >= 0:
            paragraph = text[start:].split("\n\n", 1)[0]
            if "NOT RUN" in paragraph or "FAIL" in paragraph:
                notes_missing.append(prefix)

    failures = [row["check"] for row in functional if row["result"] == "FAIL"]
    invalid = [row["check"] for row in functional
               if row["result"] not in ("PASS", "FAIL", "NOT RUN")]
    not_run = [row["check"] for row in functional if row["result"] == "NOT RUN"]
    sustained_incomplete = [row["time"] for row in sustained
                            if row["result"] != "RECORDED"]
    complete = not (
        identity_missing or identity_failed or failures or invalid or not_run
        or sustained_incomplete or notes_missing)
    return {
        "complete": complete,
        "identity_missing": identity_missing,
        "identity_failed": identity_failed,
        "functional": functional,
        "not_run": not_run,
        "failures": failures,
        "invalid_results": invalid,
        "sustained": sustained,
        "sustained_incomplete": sustained_incomplete,
        "notes_missing": notes_missing,
        "note": ("Completeness only; this does not verify that observations were "
                 "made on a real device or that Phase 1 is complete."),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", metavar="PATH", help="filled physical-device checklist")
    parser.add_argument("--json", action="store_true", help="emit a machine-readable result")
    args = parser.parse_args(argv)
    path = Path(args.report)
    try:
        if not path.is_file() or path.stat().st_size > MAX_REPORT_BYTES:
            raise OSError("report is missing or too large")
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as error:
        print(f"Unable to read Phase 1 report: {error}", file=sys.stderr)
        return 2
    result = validate_report(text)
    if args.json:
        print(json.dumps(result, indent=2, sort_keys=True))
    else:
        print(f"Phase 1 report completeness: {'COMPLETE' if result['complete'] else 'INCOMPLETE'}")
        if result["identity_missing"]:
            print("Identity fields missing: " + ", ".join(result["identity_missing"]))
        if result["identity_failed"]:
            print("Identity fields FAIL: " + ", ".join(result["identity_failed"]))
        if result["not_run"]:
            print(f"Functional checks NOT RUN: {len(result['not_run'])}")
        if result["failures"]:
            print(f"Functional checks FAIL: {len(result['failures'])}")
        if result["invalid_results"]:
            print(f"Invalid functional results: {len(result['invalid_results'])}")
        if result["sustained_incomplete"]:
            print("Sustained rows incomplete: " + ", ".join(result["sustained_incomplete"]))
        if result["notes_missing"]:
            print("Required session notes missing: " + ", ".join(result["notes_missing"]))
        print(result["note"])
    return 0 if result["complete"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
