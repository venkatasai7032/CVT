#!/usr/bin/env python3
"""Verify checksum decision logic using synthetic files; no network needed."""
import hashlib
import importlib.util
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "verify-godot-download.py"
spec = importlib.util.spec_from_file_location("godot_download_verifier", SCRIPT)
verifier = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verifier)


class GodotDownloadVerifier(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.archive = Path(self.tmp.name) / "archive"
        self.archive.write_bytes(b"Godot archive fixture\n" * 100000)

    def tearDown(self):
        self.tmp.cleanup()

    def test_match_and_modified_file(self):
        checksum = hashlib.sha512(self.archive.read_bytes()).hexdigest()
        with patch.dict(verifier.CHECKSUMS, {"editor": checksum, "templates": "0" * 128}):
            self.assertTrue(verifier.matches("editor", self.archive))
            self.assertFalse(verifier.matches("templates", self.archive))
            with patch.object(sys, "argv", [str(SCRIPT), "editor", str(self.archive)]):
                self.assertEqual(verifier.main(), 0)
            with self.archive.open("ab") as stream:
                stream.write(b"modified")
            self.assertFalse(verifier.matches("editor", self.archive))

    def test_wrong_kind_and_empty_archive(self):
        self.archive.write_bytes(b"")
        self.assertFalse(verifier.matches("editor", self.archive))
        with self.assertRaises(KeyError):
            verifier.matches("unknown", self.archive)

    def test_cli_rejects_synthetic_wrong_and_missing_files(self):
        for kind, path in [("editor", self.archive), ("templates", self.archive),
                           ("editor", self.archive.with_name("missing")), ("invalid", self.archive)]:
            result = subprocess.run([sys.executable, str(SCRIPT), kind, str(path)],
                                    capture_output=True, text=True, timeout=10)
            self.assertNotEqual(result.returncode, 0)

    def test_pinned_checksums_are_well_formed(self):
        for checksum in verifier.CHECKSUMS.values():
            self.assertEqual(len(checksum), 128)
            self.assertEqual(len(bytes.fromhex(checksum)), 64)


if __name__ == "__main__":
    unittest.main()
