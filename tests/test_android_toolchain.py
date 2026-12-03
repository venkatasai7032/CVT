#!/usr/bin/env python3
"""Tests diagnostic decisions with temporary stub executables, never a real SDK."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "check-android-toolchain.py"


class ToolchainCheck(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.env = {"PATH": os.environ.get("PATH", ""), "HOME": str(self.root)}

    def tearDown(self):
        self.tmp.cleanup()

    def executable(self, path, content="exit 0"):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("#!/bin/sh\n" + content + "\n")
        path.chmod(0o755)
        return str(path)

    def check(self):
        result = subprocess.run([sys.executable, str(SCRIPT), "--json"], env=self.env,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=20)
        payload = json.loads(result.stdout)
        return result.returncode, {c["check"]: c for c in payload["checks"]}, payload["note"]

    def ready(self):
        self.env["GODOT_BIN"] = self.executable(self.root / "godot", 'echo "4.4.1.stable.official"')
        self.env["JAVA_HOME"] = str(self.root / "jdk")
        self.executable(self.root / "jdk/bin/java", 'echo \'openjdk version "17.0.9"\' >&2')
        self.executable(self.root / "jdk/bin/javac")
        self.executable(self.root / "jdk/bin/keytool")
        self.env["ANDROID_SDK_ROOT"] = str(self.root / "sdk")
        self.executable(self.root / "sdk/platform-tools/adb")
        self.executable(self.root / "sdk/build-tools/34.0.0/apksigner")
        template = self.root / ".local/share/godot/export_templates/4.4.1.stable/android_debug.apk"
        template.parent.mkdir(parents=True)
        template.write_bytes(b"stub, not an apk")

    def test_missing_dependencies_are_reported_together(self):
        self.env["GODOT_BIN"] = str(self.root / "nonexistent")
        code, checks, note = self.check()
        self.assertEqual(code, 1)
        self.assertTrue(all(not item["ok"] for item in checks.values()))
        self.assertIn("does not verify", note)

    def test_stub_layout_and_optional_override(self):
        self.ready()
        code, checks, _ = self.check()
        self.assertEqual(code, 0)
        self.assertTrue(all(item["ok"] for item in checks.values()))
        self.env["APKSIGNER_BIN"] = str(self.root / "missing")
        code, checks, _ = self.check()
        self.assertEqual(code, 1)
        self.assertFalse(checks["apksigner"]["ok"])

    def test_rejects_wrong_versions_and_jre_without_compiler(self):
        self.ready()
        self.executable(self.root / "godot", 'echo "4.5.stable.official"')
        self.executable(self.root / "jdk/bin/java", 'echo \'openjdk version "21.0.1"\' >&2')
        code, checks, _ = self.check()
        self.assertEqual(code, 1)
        self.assertFalse(checks["godot"]["ok"])
        self.assertFalse(checks["jdk"]["ok"])
        self.executable(self.root / "jdk/bin/java", 'echo \'openjdk version "17.0.9"\' >&2')
        (self.root / "jdk/bin/javac").unlink()
        _, checks, _ = self.check()
        self.assertFalse(checks["jdk"]["ok"])

    def test_empty_template_is_rejected_and_password_is_not_printed(self):
        self.ready()
        self.env["GODOT_TEMPLATES_DIR"] = str(self.root / "custom-templates")
        template = Path(self.env["GODOT_TEMPLATES_DIR"]) / "android_debug.apk"
        template.parent.mkdir()
        template.touch()
        code, checks, _ = self.check()
        self.assertEqual(code, 1)
        self.assertFalse(checks["debug_template"]["ok"])
        template.write_bytes(b"stub")
        self.env["GODOT_ANDROID_KEYSTORE_DEBUG_PASSWORD"] = "SENSITIVE-EXAMPLE"
        result = subprocess.run([sys.executable, str(SCRIPT), "--json"], env=self.env,
                                stdout=subprocess.PIPE, text=True, check=True)
        self.assertNotIn("SENSITIVE-EXAMPLE", result.stdout)


if __name__ == "__main__":
    unittest.main()
