#!/usr/bin/env python3
"""Test sanitized CI export failure annotations using fake logs and secrets."""
import importlib.util
from pathlib import Path
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "ci-report-export.py"
spec = importlib.util.spec_from_file_location("ci_export_report", SCRIPT)
reporter = importlib.util.module_from_spec(spec)
spec.loader.exec_module(reporter)


class ExportReport(unittest.TestCase):
    def test_redacts_secrets_and_omits_sensitive_lines(self):
        fake = "do-not-publish-me"
        log = ("VP_EXPORT_STAGE=godot-export\n"
               f"ERROR: Failure for {fake} 100%\n"
               "   at: export_project (platform/android/export/export_plugin.cpp:10)\n"
               f"ERROR: password={fake}\n"
               f"normal {fake}\n")
        result = "\n".join(reporter.safe_annotations(log, {"GODOT_ANDROID_KEYSTORE_DEBUG_PASSWORD": fake}))
        self.assertNotIn(fake, result)
        self.assertNotIn("password=", result)
        self.assertIn("[redacted] 100%25", result)
        self.assertIn("export_plugin.cpp:10", result)
        self.assertIn("godot-export", result)

    def test_stage_and_bounded_output(self):
        log = "VP_EXPORT_STAGE=tests\n" + "".join(f"ERROR: {i}\n" for i in range(30))
        result = reporter.safe_annotations(log, {})
        self.assertEqual(len(result), 21)
        self.assertIn("during tests", result[0])
        self.assertNotIn("ERROR: 0", result)
        self.assertEqual(result[-1], "ERROR: 29")
        self.assertIn("during unknown", reporter.safe_annotations("not relevant", {})[0])


if __name__ == "__main__":
    unittest.main()
