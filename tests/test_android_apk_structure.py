#!/usr/bin/env python3
"""Synthetic ZIPs and a stub aapt2: not proof of a real APK export."""
import importlib.util
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest
import warnings
import zipfile

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("apk_structure", ROOT / "scripts/inspect-android-apk.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def elf(machine):
    return b'\x7fELF' + bytes([2, 1]) + bytes(12) + struct.pack('<H', machine) + b'fixture'


class ApkStructure(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.apk = self.root / "fixture.apk"
        self.aapt = self.root / "aapt2"
        self.aapt.write_text("#!/bin/sh\necho \"package: name='org.vicepatrol.mobile' versionCode='1'\"\necho application-debuggable\n")
        self.aapt.chmod(0o755)
        self.files = {
            "AndroidManifest.xml": b"fake manifest", "classes.dex": b"fake dex",
            "assets/project.binary": b"fake project",
            "lib/arm64-v8a/libgodot_android.so": elf(183),
            "lib/x86_64/libgodot_android.so": elf(62),
        }

    def tearDown(self):
        self.tmp.cleanup()

    def create(self, duplicate=None):
        with zipfile.ZipFile(self.apk, 'w') as archive:
            for name, data in self.files.items():
                archive.writestr(name, data)
            if duplicate:
                with warnings.catch_warnings():
                    warnings.simplefilter('ignore', UserWarning)
                    archive.writestr(duplicate, b"duplicate")

    def test_full_synthetic_fixture_and_bad_machine(self):
        self.create()
        report = module.inspect(self.apk, str(self.aapt))
        self.assertTrue(report['ok'])
        self.assertTrue(report['manifest_debuggable'])
        self.assertIn('not signature verification', report['note'])
        self.files["lib/arm64-v8a/libgodot_android.so"] = elf(62)
        self.create()
        report = module.inspect(self.apk, str(self.aapt))
        self.assertFalse(report['ok'])
        self.assertFalse(next(x['ok'] for x in report['checks'] if x['check'] == 'arm64-v8a'))

    def test_missing_duplicate_and_wrong_package(self):
        del self.files['assets/project.binary']
        self.create(duplicate='classes.dex')
        self.aapt.write_text("#!/bin/sh\necho \"package: name='other.app'\"\n")
        report = module.inspect(self.apk, str(self.aapt))
        self.assertFalse(report['ok'])
        failed = {x['check'] for x in report['checks'] if not x['ok']}
        self.assertTrue({'package_id', 'classes.dex', 'assets/project.binary'} <= failed)
        self.assertFalse(report['manifest_debuggable'])

    def test_empty_asset_and_invalid_elf_class(self):
        self.files['assets/project.binary'] = b''
        self.files['lib/x86_64/libgodot_android.so'] = b'\x7fELF' + bytes([1, 1]) + bytes(12) + struct.pack('<H', 62)
        self.create()
        failed = {x['check'] for x in module.inspect(self.apk, str(self.aapt))['checks'] if not x['ok']}
        self.assertIn('assets/project.binary', failed)
        self.assertIn('x86_64', failed)

    def test_cli_reports_failure_and_json(self):
        self.create()
        command = [sys.executable, str(ROOT / 'scripts/inspect-android-apk.py'), str(self.apk), '--json']
        env = dict(os.environ, AAPT2_BIN=str(self.aapt))
        result = subprocess.run(command, capture_output=True, text=True, env=env, check=False)
        self.assertEqual(result.returncode, 0)
        self.assertIn('"ok": true', result.stdout)
        self.aapt.write_text('#!/bin/sh\nexit 1\n')
        result = subprocess.run(command, capture_output=True, text=True, env=env, check=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('"ok": false', result.stdout)

    def test_aapt_failure_and_invalid_archive(self):
        self.apk.write_bytes(b'not an apk')
        report = module.inspect(self.apk, str(self.root / 'missing'))
        self.assertFalse(report['ok'])
        self.assertIsNone(report['manifest_debuggable'])
        self.assertIn('zip', [c['check'] for c in report['checks']])

    def test_sdk_discovery_and_override(self):
        sdk = self.root / 'sdk/build-tools/34.0.0'
        sdk.mkdir(parents=True)
        (sdk / 'aapt2').symlink_to(self.aapt)
        env = {'PATH': '', 'ANDROID_SDK_ROOT': str(self.root / 'sdk')}
        self.assertEqual(module.find_aapt2(env), str(sdk / 'aapt2'))
        env['AAPT2_BIN'] = str(self.root / 'missing')
        self.assertIsNone(module.find_aapt2(env))


if __name__ == '__main__':
    unittest.main()
