#!/usr/bin/env python3
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch
spec = importlib.util.spec_from_file_location("heartbeat", Path(__file__).with_name("glexgram-build-heartbeat.py"))
h = importlib.util.module_from_spec(spec)
spec.loader.exec_module(h)

class ProgressTests(unittest.TestCase):
    def test_latest_progress(self):
        self.assertEqual(h.progress(b"[2 / 3] foo\r[1,023 / 2,000] PRIVATE"), (1023, 2000))
    def test_missing_or_invalid(self):
        self.assertIsNone(h.progress(b"secret: [10 / 20]\n[21 / 20] nope\n[1 / 999999999999] nope"))
    def test_info(self):
        self.assertEqual(h.progress(b"INFO: [0 / 12]"), (0, 12))
    def test_top(self):
        out = "CPU usage: 1% user, 2% sys, 97% idle\nPhysMem: 5G used\nCPU usage: 70.1% user, 25.2% sys, 4.7% idle\nPhysMem: 12G used (2G wired), 3G unused."
        self.assertEqual(h.top_metrics(out), (95.3,12288))
        self.assertEqual(h.top_metrics("PRIVATE"),(None,None))

class ObserverTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.obs = h.LogObserver(self.root,time.time())
        self.folder = self.root / "glexgram-simulator.test"
        self.folder.mkdir()
        self.path = self.folder / "build.log"
    def tearDown(self):
        self.tmp.cleanup()
    def test_initial_missing(self):
        self.assertEqual(self.obs.sample(time.time()), (None,None,None,None))
    def test_updates_and_timestamp(self):
        self.path.write_bytes(b"[1 / 12] /secret/path\n")
        a = self.obs.sample(time.time())
        self.assertEqual(a[:2],(1,12))
        self.assertTrue(a[2].endswith("Z"))
        with self.path.open("ab") as f:
            f.write(b"[7 / 12] keys NEVER_PRINT\r")
        self.assertEqual(self.obs.sample(time.time())[:2],(7,12))
    def test_split_line(self):
        self.path.write_bytes(b"[1 /")
        self.assertIsNone(self.obs.sample(time.time())[0])
        with self.path.open("ab") as f:
            f.write(b" 12] hidden\n")
        self.assertEqual(self.obs.sample(time.time())[:2],(1,12))
    def test_truncated_new_phase(self):
        self.path.write_bytes(b"[111 / 222] private text\n")
        self.assertEqual(self.obs.sample(time.time())[:2],(111,222))
        self.path.write_bytes(b"[1 / 2]\n")
        self.assertEqual(self.obs.sample(time.time())[:2],(1,2))
    def test_ambiguous_paths(self):
        self.path.write_bytes(b"[1 / 12]")
        other = self.root / "glexgram-simulator.other"
        other.mkdir()
        (other / "build.log").write_bytes(b"[2 / 12]")
        self.assertEqual(self.obs.sample(time.time()),(None,None,None,None))
    def test_symlink_rejected(self):
        target = self.root/"private"; target.write_bytes(b"[91 / 99]")
        self.path.symlink_to(target)
        self.assertEqual(self.obs.sample(time.time()),(None,None,None,None))
    def test_bounded_tail(self):
        self.path.write_bytes(b"x"*(h.LIMIT+128)+b"\n[9 / 10] secret\n")
        self.assertEqual(self.obs.sample(time.time())[:2],(9,10))
    def test_device_scope_isolated_from_simulator(self):
        self.path.write_bytes(b"[5 / 10] simulator hidden\n")
        folder=self.root/"glexgram-device-build.test";folder.mkdir()
        (folder/"build.log").write_bytes(b"[4 / 8] device hidden\n")
        obs=h.LogObserver(self.root,time.time(),"device")
        self.assertEqual(obs.sample(time.time())[:2],(4,8))
        self.assertEqual(self.obs.sample(time.time())[:2],(5,10))
    def test_invalid_kind_rejected(self):
        with self.assertRaises(KeyError):
            h.LogObserver(self.root,time.time(),"private")
    def test_telemetry_no_private_text(self):
        self.path.write_bytes(b"token=NEVER_PRINT\n[2 / 8] /confidential/source.swift\n")
        with patch.object(h,"mac_metrics",return_value=(25.0,123,4096)):
            result=h.snapshot(self.obs,time.time())
        self.assertEqual(set(result), {"bazel_completed","bazel_total","cpu_busy_pct","ram_used_mib","ram_total_mib","disk_free_mib","build_log_updated_utc","build_log_age_s"})
        serialized=json.dumps(result)
        self.assertNotIn("NEVER_PRINT",serialized)
        self.assertNotIn("confidential",serialized)
        self.assertNotIn(str(self.root),serialized)
        self.assertEqual(result["bazel_completed"],2)

if __name__ == "__main__":
    unittest.main()
