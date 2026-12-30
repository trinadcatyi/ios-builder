#!/usr/bin/env python3
"""Exercise existing public demo CMS encryption with generated test data/keys only.

Run: python3 tests/test_public_cms_fixture.py
Requires OpenSSL 3. Never uses repository certificates or private sources.
"""
import pathlib
import subprocess
import tempfile
import unittest


class PublicCMSFixtureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        cls.root = pathlib.Path(cls.temp.name)
        cls.source = cls.root / "PublicFixture.swift"
        cls.payload = b'import Foundation\nprint("Public diagnostic fixture 27.1")\n'
        cls.source.write_bytes(cls.payload)
        for recipient in ("fixture", "unrelated"):
            cls.run_openssl("req", "-new", "-x509", "-newkey", "rsa:3072",
                            "-nodes", "-days", "1", "-subj", "/CN=Public fixture test/",
                            "-keyout", str(cls.root / (recipient + ".key")),
                            "-out", str(cls.root / (recipient + ".pem"))).check_returncode()

    @staticmethod
    def run_openssl(*args):
        return subprocess.run(["openssl", *args], capture_output=True)

    def encrypt_fixture(self, output):
        self.run_openssl("cms", "-encrypt", "-binary", "-aes-256-gcm",
                         "-in", str(self.source), "-outform", "DER", "-out", str(output),
                         "-recip", str(self.root / "fixture.pem"),
                         "-keyopt", "rsa_padding_mode:oaep",
                         "-keyopt", "rsa_oaep_md:sha256").check_returncode()

    def decrypt_fixture(self, input_file, recipient="fixture"):
        return self.run_openssl("cms", "-decrypt", "-binary", "-inform", "DER",
                                "-in", str(input_file),
                                "-recip", str(self.root / (recipient + ".pem")),
                                "-inkey", str(self.root / (recipient + ".key")))

    def test_roundtrip(self):
        encrypted = self.root / "roundtrip.cms"
        self.encrypt_fixture(encrypted)
        result = self.decrypt_fixture(encrypted)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, self.payload)

    def test_encryption_randomized(self):
        first = self.root / "first.cms"
        second = self.root / "second.cms"
        self.encrypt_fixture(first)
        self.encrypt_fixture(second)
        self.assertNotEqual(first.read_bytes(), second.read_bytes())

    def test_wrong_key_rejected(self):
        encrypted = self.root / "wrong-key.cms"
        self.encrypt_fixture(encrypted)
        self.assertNotEqual(self.decrypt_fixture(encrypted, "unrelated").returncode, 0)

    def test_corruption_rejected(self):
        encrypted = self.root / "corruption.cms"
        self.encrypt_fixture(encrypted)
        data = bytearray(encrypted.read_bytes())
        data[-1] ^= 1
        encrypted.write_bytes(data)
        self.assertNotEqual(self.decrypt_fixture(encrypted).returncode, 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
