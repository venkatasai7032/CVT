"""Tests for the physical-device frame-pacing collector; no device is contacted."""
from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "capture-android-frame-pacing.py"


def load_module():
    spec = importlib.util.spec_from_file_location("frame_pacing", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def frame_fixture(count=120, *, slow_frames=1):
    lines = [
        "Some bounded preamble",
        "---PROFILEDATA---",
        "Flags,IntendedVsync,Vsync,OldestInputEvent,NewestInputEvent,FrameCompleted,",
    ]
    for index in range(count):
        intended = 1_000_000_000_000 + index * 20_000_000
        duration = 16_000_000
        if index < slow_frames:
            duration = 33_000_000
        lines.append(
            f"0,{intended},{intended},0,0,{intended + duration},")
    lines.append("1,1,1,0,0,9000000000,")
    lines.append("---PROFILEDATA---")
    return "\n".join(lines) + "\n"


class FramePacing(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.module = load_module()
        self.adb = self.root / "adb"
        self.adb.write_text("""#!/usr/bin/env python3
import os, sys
args = sys.argv[1:]
if args == ['devices']:
    print('List of devices attached')
    print(os.environ.get('TEST_SERIAL', 'private-device') + '\\t' + os.environ.get('TEST_STATE', 'device'))
elif args[:1] == ['-s'] and args[2:4] == ['shell', 'getprop']:
    props = {
        'ro.kernel.qemu': os.environ.get('TEST_QEMU', '0'),
        'ro.product.manufacturer': 'TestMaker',
        'ro.product.model': 'TestPhone',
        'ro.build.version.release': '14',
        'ro.build.version.sdk': '34',
    }
    print(props[args[4]])
elif args[:1] == ['-s'] and args[2:] == ['shell', 'dumpsys', 'gfxinfo', 'org.vicepatrol.mobile', 'framestats']:
    with open(os.environ['TEST_FRAMESTATS'], encoding='utf-8') as handle:
        print(handle.read(), end='')
else:
    print('unsupported fake adb call', file=sys.stderr)
    sys.exit(1)
""")
        self.adb.chmod(self.adb.stat().st_mode | stat.S_IXUSR)
        self.fixture = self.root / "frames.txt"
        self.fixture.write_text(frame_fixture())
        self.env = dict(os.environ)
        self.env.update(
            ADB_BIN=str(self.adb),
            TEST_FRAMESTATS=str(self.fixture),
            ANDROID_SERIAL="private-device",
        )

    def tearDown(self):
        self.temp.cleanup()

    def run_tool(self, *args):
        return subprocess.run(
            [sys.executable, str(SCRIPT), *args], env=self.env,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=20)

    def test_bounded_process_output_and_timeout(self):
        with self.assertRaises(ValueError):
            self.module.run_bounded([
                sys.executable, "-c",
                "import sys; sys.stdout.write('x' * (1024 * 1024 + 10)); sys.stdout.flush()",
            ])
        with self.assertRaises(subprocess.TimeoutExpired):
            self.module.run_bounded(
                [sys.executable, "-c", "import time; time.sleep(10)"], timeout=0.05)
        code, output = self.module.run_bounded(
            [sys.executable, "-c", "print('bounded')"], timeout=5)
        self.assertEqual((code, output), (0, "bounded\n"))

    def test_parser_uses_columns_by_name_and_excludes_flagged_rows(self):
        parsed = self.module.parse_framestats("""---PROFILEDATA---
Flags,FrameCompleted,IntendedVsync,
0,1010000000,1000000000,
0,2020000000,2000000000,
1,3030000000,3000000000,
0,not-a-timestamp,4000000000,
0,4040000000,4000000000,
---PROFILEDATA---
---PROFILEDATA---
Flags,IntendedVsync,FrameCompleted,
0,5000000000,5050000000,
---PROFILEDATA---
""")
        summary = self.module.summarize(parsed)
        self.assertEqual(summary["frames"], 4)
        self.assertEqual(summary["flagged_rows"], 1)
        self.assertEqual(summary["invalid_rows"], 1)
        self.assertEqual(summary["profile_blocks"], 2)
        self.assertEqual(summary["p50_ms"], 20.0)
        self.assertEqual(summary["p95_ms"], 50.0)
        self.assertEqual(summary["max_ms"], 50.0)

    def test_parser_rejects_truncated_or_missing_blocks(self):
        with self.assertRaises(ValueError):
            self.module.parse_framestats("---PROFILEDATA---\nFlags,IntendedVsync,FrameCompleted,\n0,1,2,\n")
        with self.assertRaises(ValueError):
            self.module.parse_framestats("No process found\n")
        with self.assertRaises(ValueError):
            self.module.parse_framestats("---PROFILEDATA---\nFlags,WrongColumn\n0,1\n---PROFILEDATA---\n")

    def test_physical_capture_writes_sanitized_summary(self):
        output = self.root / "frames.json"
        result = self.run_tool("--output", str(output), "--budget-ms", "20", "--json")
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(output.read_text())
        self.assertEqual(report["device"]["model"], "TestPhone")
        self.assertEqual(report["frame_timing"]["frames"], 120)
        self.assertEqual(report["frame_timing"]["flagged_rows"], 1)
        self.assertEqual(report["budget"]["over_budget_frames"], 1)
        self.assertEqual(report["frame_timing"]["p95_ms"], 16.0)
        self.assertNotIn("private-device", output.read_text())
        self.assertNotIn("1000000000000", output.read_text())
        self.assertIn("Not independent GPU/presentation timing", report["scope"])

    def test_existing_output_requires_force(self):
        output = self.root / "frames.json"
        output.write_text("preserve me")
        result = self.run_tool("--output", str(output))
        self.assertEqual(result.returncode, 2)
        self.assertEqual(output.read_text(), "preserve me")
        result = self.run_tool("--output", str(output), "--force")
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_qemu_and_no_process_are_not_evidence(self):
        output = self.root / "frames.json"
        self.env["TEST_QEMU"] = "1"
        result = self.run_tool("--output", str(output))
        self.assertEqual(result.returncode, 1)
        self.assertIn("physical", result.stderr)
        self.assertFalse(output.exists())
        self.env["TEST_QEMU"] = "0"
        self.fixture.write_text("No process found\n")
        result = self.run_tool("--output", str(output))
        self.assertEqual(result.returncode, 1)
        self.assertIn("No PROFILEDATA", result.stderr)
        self.assertFalse(output.exists())

    def test_low_frame_count_and_bad_arguments_are_rejected(self):
        output = self.root / "frames.json"
        self.fixture.write_text(frame_fixture(count=4))
        result = self.run_tool("--output", str(output))
        self.assertEqual(result.returncode, 1)
        self.assertIn("Insufficient usable frames", result.stderr)
        self.assertFalse(output.exists())
        result = self.run_tool("--output", str(output), "--min-frames", "0")
        self.assertEqual(result.returncode, 2)
        result = self.run_tool("--output", str(output), "--budget-ms", "0")
        self.assertEqual(result.returncode, 2)


if __name__ == "__main__":
    unittest.main()
