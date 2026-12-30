#!/usr/bin/env python3
"""Offline checks for the two standalone PUBLIC demo workflows.

Run from the repository root:
    python3 tests/test_public_probe.py

Requires PyYAML and Bash. Does not invoke Xcode, connect to GitHub,
read secrets, compile a private project, or start an Actions run.
"""
import pathlib
import json
import os
import sys
import tempfile
import re
import subprocess
import unittest
import yaml

ROOT = pathlib.Path(__file__).resolve().parents[1]
WORKFLOWS = ("build-ipa.yml", "simulator-probe.yml")


class PublicProbeTests(unittest.TestCase):
    def workflow(self, filename):
        return yaml.load(
            (ROOT / ".github/workflows" / filename).read_text(),
            Loader=yaml.BaseLoader,
        )

    def test_manual_dispatch_only(self):
        for filename in WORKFLOWS:
            with self.subTest(filename=filename):
                self.assertEqual(set(self.workflow(filename)["on"]), {"workflow_dispatch"})

    def test_read_only_permissions(self):
        for filename in WORKFLOWS:
            with self.subTest(filename=filename):
                self.assertEqual(self.workflow(filename).get("permissions"), {"contents": "read"})

    def test_no_secret_refs(self):
        for filename in WORKFLOWS:
            with self.subTest(filename=filename):
                raw = (ROOT / ".github/workflows" / filename).read_text()
                self.assertNotRegex(raw, r"\bsecrets\b")

    def test_actions_pinned_and_checkout_read_only(self):
        for filename in WORKFLOWS:
            for job in self.workflow(filename)["jobs"].values():
                for step in job["steps"]:
                    if "uses" not in step:
                        continue
                    with self.subTest(filename=filename, action=step["uses"]):
                        self.assertRegex(step["uses"], r"@[0-9a-f]{40}$")
                        if step["uses"].startswith("actions/checkout@"):
                            self.assertEqual(step.get("with", {}).get("persist-credentials"), "false")

    def test_inline_bash_syntax(self):
        for filename in WORKFLOWS:
            for job in self.workflow(filename)["jobs"].values():
                for step in job["steps"]:
                    if "run" not in step:
                        continue
                    with self.subTest(filename=filename, step=step.get("name")):
                        proc = subprocess.run(["bash", "-n"], input=step["run"],
                                              text=True, capture_output=True)
                        self.assertEqual(proc.returncode, 0, proc.stderr)

    def test_xcode_27_1_pinned(self):
        for filename in WORKFLOWS:
            with self.subTest(filename=filename):
                for job in self.workflow(filename)["jobs"].values():
                    self.assertEqual(job["runs-on"], "xcode-27")
                    self.assertEqual(job["env"]["DEVELOPER_DIR"],
                                     "/Applications/Xcode_27.1.app/Contents/Developer")
                    checks = [s["run"] for s in job["steps"]
                              if s.get("name") == "Verify Xcode 27.1 and ARM64 environment"]
                    self.assertEqual(len(checks), 1)
                    self.assertIn('= "Xcode 27.1"', checks[0])

    def run_mock_preflight(self, version, sdk, architecture):
        workflow = self.workflow("build-ipa.yml")
        step = next(s for s in workflow["jobs"]["build"]["steps"]
                    if s.get("name") == "Verify Xcode 27.1 and ARM64 environment")
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            for tool, output in (("uname", architecture), ("xcodebuild", version),
                                 ("xcrun", sdk)):
                script = root / tool
                script.write_text("#!/bin/sh\nprintf '%s\\n' \"" + output + "\"\n")
                script.chmod(0o700)
            return subprocess.run(["bash", "-c", step["run"]], text=True, capture_output=True,
                                  env={**os.environ, "PATH": tmp + os.pathsep + os.environ["PATH"],
                                       "DEVELOPER_DIR": tmp})

    def test_preflight_accepts_expected_toolchain(self):
        result = self.run_mock_preflight("Xcode 27.1", "27.1", "arm64")
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_preflight_rejects_other_toolchain_or_architecture(self):
        for args in (("Xcode 27.2", "27.1", "arm64"),
                     ("Xcode 27.1", "27.2", "arm64"),
                     ("Xcode 27.1", "27.1", "x86_64")):
            with self.subTest(args=args):
                self.assertNotEqual(self.run_mock_preflight(*args).returncode, 0)

    def select_simulator(self, devices):
        workflow = self.workflow("simulator-probe.yml")
        step = next(s for s in workflow["jobs"]["simulator"]["steps"]
                    if s.get("name") == "Choose available iOS 27.1 iPhone Simulator")
        code = step["run"].split("python3 - <<'PY'\n", 1)[1].split("\nPY", 1)[0]
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            (root / "available-devices.json").write_text(json.dumps({"devices": devices}))
            env_file = root / "github-env"
            result = subprocess.run([sys.executable, "-c", code], text=True, capture_output=True,
                                    env={**os.environ, "RUNNER_TEMP": tmp,
                                         "GITHUB_ENV": str(env_file)})
            return result, env_file.read_text() if env_file.exists() else ""

    def test_simulator_rejects_newer_incompatible_runtime(self):
        result, env = self.select_simulator({
            "com.apple.CoreSimulator.SimRuntime.iOS-27-2": [
                {"name": "iPhone 18 Pro Max", "udid": "NEWER", "isAvailable": True}],
            "com.apple.CoreSimulator.SimRuntime.iOS-27-1": [
                {"name": "iPhone Duo", "udid": "COMPATIBLE", "isAvailable": True}],
        })
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(env, "SIM_UDID=COMPATIBLE\n")

    def test_simulator_fails_without_compatible_runtime(self):
        result, env = self.select_simulator({
            "com.apple.CoreSimulator.SimRuntime.iOS-27-2": [
                {"name": "iPhone 18 Pro Max", "udid": "NEWER", "isAvailable": True}],
            "com.apple.CoreSimulator.SimRuntime.iOS-27-1": [
                {"name": "iPhone Duo", "udid": "UNAVAILABLE", "isAvailable": False}],
        })
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(env, "")

    def test_public_build_script_syntax(self):
        proc = subprocess.run(["bash", "-n", str(ROOT / "scripts/build-probe.sh")],
                              text=True, capture_output=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=2)
