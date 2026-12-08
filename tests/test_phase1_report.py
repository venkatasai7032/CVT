"""Tests for the physical Phase 1 checklist completeness validator."""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "check-phase1-report.py"
TEMPLATE = Path(__file__).resolve().parents[1] / "docs" / "PHASE1_DEVICE_TEST.md"


def load_module():
    spec = importlib.util.spec_from_file_location("phase1_report", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def completed(template: str) -> str:
    text = template
    while "| NOT RUN |" in text:
        text = text.replace("| NOT RUN |", "| PASS |", 1)
    return text.replace("NOT RUN", "OBSERVED")


class Phase1Report(unittest.TestCase):
    def setUp(self):
        self.module = load_module()
        self.template = TEMPLATE.read_text()

    def test_template_is_incomplete_and_needs_no_edits_to_parse(self):
        result = self.module.validate_report(self.template)
        self.assertFalse(result["complete"])
        self.assertEqual(len(result["identity_missing"]), 8)
        self.assertEqual(len(result["not_run"]), 13)
        self.assertEqual(len(result["sustained_incomplete"]), 4)
        self.assertTrue(result["notes_missing"])
        self.assertEqual(result["failures"], [])
        self.assertEqual(result["invalid_results"], [])

    def test_completed_checklist_is_complete(self):
        result = self.module.validate_report(completed(self.template))
        self.assertTrue(result["complete"], result)
        self.assertEqual(result["identity_missing"], [])
        self.assertEqual(result["not_run"], [])
        self.assertEqual(result["sustained_incomplete"], [])
        self.assertEqual(result["notes_missing"], [])

    def test_failure_and_invalid_result_block_completion(self):
        failed = completed(self.template).replace("| PASS |", "| FAIL |", 1)
        result = self.module.validate_report(failed)
        self.assertFalse(result["complete"])
        self.assertEqual(len(result["failures"]), 1)
        invalid = completed(self.template).replace("| PASS |", "| MAYBE |", 1)
        result = self.module.validate_report(invalid)
        self.assertFalse(result["complete"])
        self.assertEqual(len(result["invalid_results"]), 1)
        sustained_fail = completed(self.template).replace(
            "| 1 min | PASS | PASS | PASS |",
            "| 1 min | FAIL | PASS | PASS |", 1)
        result = self.module.validate_report(sustained_fail)
        self.assertFalse(result["complete"])
        self.assertEqual(result["sustained_incomplete"], ["1 min"])
        identity_fail = completed(self.template).replace(
            "- APK SHA-256: OBSERVED", "- APK SHA-256: FAIL", 1)
        result = self.module.validate_report(identity_fail)
        self.assertFalse(result["complete"])
        self.assertIn("APK SHA-256", result["identity_failed"])

    def test_missing_or_unresolved_rows_block_completion(self):
        missing = completed(self.template).replace(
            "| Install, launch and remain running for 1 minute |",
            "| Removed required row |", 1)
        result = self.module.validate_report(missing)
        self.assertFalse(result["complete"])
        self.assertIn("Install, launch and remain running for 1 minute",
                      [row["check"] for row in result["functional"] if row["result"] == "MISSING"])
        unresolved = completed(self.template).replace(
            "| 1 min | PASS | PASS | PASS |",
            "| 1 min | NOT RUN | PASS | PASS |", 1)
        result = self.module.validate_report(unresolved)
        self.assertFalse(result["complete"])
        self.assertEqual(result["sustained_incomplete"], ["1 min"])
        notes = completed(self.template).replace(
            "Memory peak and method: OBSERVED.",
            "Memory peak and method: NOT RUN.", 1)
        result = self.module.validate_report(notes)
        self.assertFalse(result["complete"])
        self.assertIn("Memory peak and method:", result["notes_missing"])
        thermal_notes = completed(self.template).replace(
            "crashes, visible stutters, battery changes and reproduction details: OBSERVED.",
            "crashes, visible stutters, battery changes and reproduction details: NOT RUN.", 1)
        result = self.module.validate_report(thermal_notes)
        self.assertFalse(result["complete"])
        self.assertIn("Device/OS thermal warnings, throttling,", result["notes_missing"])

    def test_cli_exit_codes_and_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            template = directory / "template.md"
            template.write_text(self.template)
            complete = directory / "complete.md"
            complete.write_text(completed(self.template))
            for path, expected in ((template, 1), (complete, 0), (directory / "missing.md", 2)):
                result = subprocess.run(
                    [sys.executable, str(SCRIPT), str(path), "--json"],
                    stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                    text=True, timeout=20)
                self.assertEqual(result.returncode, expected, result.stderr)
                if expected != 2:
                    payload = json.loads(result.stdout)
                    self.assertEqual(payload["complete"], expected == 0)


if __name__ == "__main__":
    unittest.main()
