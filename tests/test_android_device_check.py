#!/usr/bin/env python3
"""Tests with a fake ADB executable; no device is contacted."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "check-android-device.py"


def module_digest(path):
    import hashlib
    return hashlib.sha256(path.read_bytes()).hexdigest()


class DeviceCheck(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.adb = self.root / "adb"
        self.adb.write_text('''#!/usr/bin/env python3
import os, sys
args = sys.argv[1:]
if args == ['devices']:
    print('List of devices attached')
    print(os.environ.get('TEST_DEVICES', '').replace(',', '\\n'))
elif args[:1] == ['-s'] and args[2:4] == ['shell', 'getprop']:
    props = {'ro.product.manufacturer': 'TestMaker', 'ro.product.model': 'TestPhone', 'ro.build.version.release': '14',
             'ro.build.version.sdk': '34', 'ro.product.cpu.abi': 'arm64-v8a',
             'ro.kernel.qemu': os.environ.get('TEST_QEMU', '0')}
    print(props.get(args[4], ''))
elif args[:1] == ['-s'] and args[2:4] == ['shell', 'wm']:
    if args[4:] == ['size']:
        print(os.environ.get('TEST_WM_SIZE', 'Physical size: 1080x2400'))
    elif args[4:] == ['density']:
        print(os.environ.get('TEST_WM_DENSITY', 'Physical density: 440'))
    else:
        sys.exit(1)
elif args[:1] == ['-s'] and args[2:6] == ['shell', 'pm', 'list', 'packages']:
    if os.environ.get('TEST_INSTALLED') == '1':
        print('package:org.vicepatrol.mobile')
elif args[:1] == ['-s'] and args[2:5] == ['shell', 'pm', 'path']:
    print(os.environ.get('TEST_APK_PATHS', 'package:/data/app/~~abc/org.vicepatrol.mobile-abc/base.apk').replace(',', '\\n'))
elif args[:1] == ['-s'] and args[2:4] == ['exec-out', 'cat']:
    if os.environ.get('TEST_MARKER'):
        open(os.environ['TEST_MARKER'], 'w').write(args[4])
    if os.environ.get('TEST_READ_FAIL') == '1':
        sys.exit(1)
    if os.environ.get('TEST_SLEEP') == '1':
        import time
        time.sleep(5)
    sys.stdout.buffer.write(os.environ.get('TEST_APK_CONTENT', '').encode())
else:
    sys.exit(1)
''')
        self.adb.chmod(0o755)
        self.env = {"PATH": os.environ.get("PATH", ""), "ADB_BIN": str(self.adb)}

    def tearDown(self):
        self.tmp.cleanup()

    def check(self, *args):
        result = subprocess.run([sys.executable, str(SCRIPT), "--json", *args], env=self.env,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=20)
        return result.returncode, json.loads(result.stdout), result.stdout

    def test_missing_adb_and_no_device(self):
        self.env["ADB_BIN"] = str(self.root / "missing")
        code, report, _ = self.check()
        self.assertEqual(code, 1)
        self.assertIn("ADB executable not found", report["status"])
        self.env["ADB_BIN"] = str(self.adb)
        code, report, _ = self.check()
        self.assertEqual(code, 1)
        self.assertIn("No Android device", report["status"])

    def test_unauthorized_and_missing_package(self):
        self.env["TEST_DEVICES"] = "private-serial unauthorized"
        _, report, _ = self.check()
        self.assertIn("authorization", report["status"])
        self.env["TEST_DEVICES"] = "private-serial device"
        _, report, output = self.check()
        self.assertIn("not found", report["status"])
        self.assertNotIn("private-serial", output)
        self.assertNotIn("/data/app/", output)

    def test_one_authorized_device_and_selected_multiple(self):
        self.env["TEST_DEVICES"] = "private-a device"
        self.env["TEST_INSTALLED"] = "1"
        code, report, output = self.check()
        self.assertEqual(code, 0)
        self.assertEqual(report["model"], "TestPhone")
        self.assertNotIn("private-a", output)
        self.assertIn("does not verify", report["note"])
        self.env["TEST_DEVICES"] = "private-a device,private-b device"
        code, report, _ = self.check()
        self.assertEqual(code, 1)
        self.assertIn("Multiple", report["status"])
        self.env["ANDROID_SERIAL"] = "private-b"
        code, report, output = self.check()
        self.assertEqual(code, 0)
        self.assertNotIn("private-b", output)

    def test_identity_markdown_is_bounded_and_explicitly_not_run(self):
        spec = importlib.util.spec_from_file_location("device_check", SCRIPT)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        report = {
            "manufacturer": "Test|Maker",
            "model": "Phone",
            "status": "Ready for manual testing",
            "apk_sha256": "a" * 64,
            "apk_match": True,
            "screen_physical_size": "1080x2400",
        }
        text = module.render_identity_markdown(report, "b" * 40)
        self.assertIn("Source commit: " + "b" * 40, text)
        self.assertIn("APK SHA-256: " + "a" * 64, text)
        self.assertIn(r"Test\|Maker", text)
        self.assertIn("physical size / density: 1080x2400 / NOT RUN", text)
        self.assertIn("functional and sustained-session checks remain NOT RUN", text)
        self.assertNotIn("private-serial", text)

    def test_markdown_output_requires_force_to_replace(self):
        self.env.update(
            TEST_DEVICES="private-device device",
            TEST_INSTALLED="1",
            TEST_APK_CONTENT="fixture bytes",
            TEST_MARKER=str(self.root / "read"),
        )
        apk = self.root / "build.apk"
        apk.write_bytes(b"fixture bytes")
        output = self.root / "identity.md"
        code, report, _ = self.check(
            "--compare-apk", str(apk), "--markdown", str(output))
        self.assertEqual(code, 0)
        self.assertTrue(report["apk_match"])
        self.assertEqual(report["apk_sha256"], module_digest(apk))
        text = output.read_text()
        self.assertIn("Phase 1 physical-device identity", text)
        self.assertIn("functional and sustained-session checks remain NOT RUN", text)
        self.assertNotIn("private-device", text)
        args = [sys.executable, str(SCRIPT), "--compare-apk", str(apk),
                "--markdown", str(output)]
        result = subprocess.run(args, env=self.env, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, text=True, timeout=20)
        self.assertEqual(result.returncode, 2)
        self.assertIn("Refusing to overwrite", result.stderr)
        result = subprocess.run(args + ["--force"], env=self.env,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                text=True, timeout=20)
        self.assertEqual(result.returncode, 0)

    def test_identity_metadata_and_emulator_rejection(self):
        self.env.update(TEST_DEVICES="private-device device", TEST_INSTALLED="1")
        code, report, output = self.check()
        self.assertEqual(code, 0)
        self.assertEqual(report["sdk"], "34")
        self.assertEqual(report["abi"], "arm64-v8a")
        self.assertEqual(report["screen_physical_size"], "1080x2400")
        self.assertEqual(report["screen_physical_density"], "440")
        self.assertNotIn("private-device", output)
        self.env["TEST_WM_SIZE"] = "Physical size: 1080x2400\nOverride size: 999999x1\nIgnore: evil"
        _, report, _ = self.check()
        self.assertEqual(report["screen_physical_size"], "1080x2400")
        self.assertNotIn("screen_override_size", report)
        self.env["TEST_QEMU"] = "1"
        code, report, _ = self.check()
        self.assertEqual(code, 1)
        self.assertTrue(report["virtual_device"])
        self.assertFalse(report["ready"])
        self.assertIn("emulator", report["status"])

    def test_sdk_discovery_and_substring_package_does_not_match(self):
        sdk_bin = self.root / "sdk" / "platform-tools"
        sdk_bin.mkdir(parents=True)
        (sdk_bin / "adb").symlink_to(self.adb)
        del self.env["ADB_BIN"]
        self.env["ANDROID_SDK_ROOT"] = str(self.root / "sdk")
        self.env["TEST_DEVICES"] = "one device"
        self.env["TEST_INSTALLED"] = "1"
        code, _, _ = self.check()
        self.assertEqual(code, 0)
        self.adb.write_text(self.adb.read_text().replace(
            "package:org.vicepatrol.mobile'", "package:org.vicepatrol.mobile.extra'"))
        code, report, _ = self.check()
        self.assertEqual(code, 1)
        self.assertIn("not found", report["status"])

    def test_opt_in_apk_match_mismatch_and_read_failure(self):
        self.env.update(TEST_DEVICES="private-device device", TEST_INSTALLED="1",
                        TEST_APK_CONTENT="fixture bytes", TEST_MARKER=str(self.root / "read"))
        apk = self.root / "build.apk"
        apk.write_bytes(b"fixture bytes")
        code, report, output = self.check("--compare-apk", str(apk))
        self.assertEqual(code, 0)
        self.assertTrue(report["apk_match"])
        self.assertTrue(report["ready"])
        self.assertNotIn("private-device", output)
        self.assertNotIn("/data/app/", output)
        self.assertIn("does not verify", report["note"])
        # ADB arguments are remote-shell quoted, despite an allowlisted path.
        self.assertTrue((self.root / "read").read_text().startswith("'"))
        apk.write_bytes(b"different bytes")
        code, report, _ = self.check("--compare-apk", str(apk))
        self.assertEqual(code, 1)
        self.assertFalse(report["ready"])
        self.assertFalse(report["apk_match"])
        self.assertIn("does not match", report["status"])
        self.env["TEST_READ_FAIL"] = "1"
        _, report, _ = self.check("--compare-apk", str(apk))
        self.assertIn("Unable to read", report["status"])
        self.assertIsNone(report["apk_match"])
        self.env.pop("TEST_READ_FAIL")
        self.env["TEST_APK_CONTENT"] = ""
        _, report, _ = self.check("--compare-apk", str(apk))
        self.assertIn("Unable to read", report["status"])
        apk.write_bytes(b"")
        _, report, _ = self.check("--compare-apk", str(apk))
        self.assertIn("empty/too large", report["status"])
        _, report, _ = self.check("--compare-apk", str(self.root / "missing.apk"))
        self.assertIn("could not be read", report["status"])

    def test_apk_path_validation_and_split_refusal(self):
        self.env.update(TEST_DEVICES="one device", TEST_INSTALLED="1",
                        TEST_APK_CONTENT="bytes", TEST_MARKER=str(self.root / "read"))
        apk = self.root / "build.apk"
        apk.write_bytes(b"bytes")
        for path in [
            "package:/data/app/a/base.apk,package:/data/app/a/split_config.apk",
            "package:/data/app/a/base.apk;touch /tmp/should-not-exist",
            "package:/data/app/a/../base.apk",
            "package:/mnt/expand/a/base.apk",
            "garbage",
        ]:
            self.env["TEST_APK_PATHS"] = path
            code, report, _ = self.check("--compare-apk", str(apk))
            self.assertEqual(code, 1, path)
            self.assertIsNone(report["apk_match"], path)
            self.assertFalse((self.root / "read").exists(), path)

    def test_stream_timeout_and_size_caps(self):
        spec = importlib.util.spec_from_file_location("device_check", SCRIPT)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        apk = self.root / "build.apk"
        apk.write_bytes(b"123456789")
        module.MAX_APK_BYTES = 8
        with self.assertRaises(ValueError):
            module.local_apk_digest(str(apk))
        old_content, old_sleep = os.environ.get("TEST_APK_CONTENT"), os.environ.get("TEST_SLEEP")
        try:
            os.environ["TEST_APK_CONTENT"] = "123456789"
            os.environ.pop("TEST_SLEEP", None)
            with self.assertRaises(ValueError):
                module.installed_apk_digest(str(self.adb), "one", "/data/app/a/base.apk")
            module.APK_TIMEOUT_SECONDS = 0.15
            os.environ["TEST_SLEEP"] = "1"
            with self.assertRaises(TimeoutError):
                module.installed_apk_digest(str(self.adb), "one", "/data/app/a/base.apk")
        finally:
            for key, value in (("TEST_APK_CONTENT", old_content), ("TEST_SLEEP", old_sleep)):
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value

    def test_requested_device_is_missing_or_offline(self):
        self.env["TEST_DEVICES"] = "one offline"
        self.env["ANDROID_SERIAL"] = "missing"
        _, report, _ = self.check()
        self.assertIn("not connected", report["status"])
        self.env["ANDROID_SERIAL"] = "one"
        _, report, _ = self.check()
        self.assertIn("offline", report["status"])


if __name__ == "__main__":
    unittest.main()
