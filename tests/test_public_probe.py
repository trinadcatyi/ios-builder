#!/usr/bin/env python3
"""Offline checks for the two standalone PUBLIC demo workflows.

Run from the repository root:
    python3 tests/test_public_probe.py

Requires PyYAML and Bash. Does not invoke Xcode, connect to GitHub,
read secrets, compile a private project, or start an Actions run.
"""
import pathlib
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

    def test_public_build_script_syntax(self):
        proc = subprocess.run(["bash", "-n", str(ROOT / "scripts/build-probe.sh")],
                              text=True, capture_output=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)


if __name__ == "__main__":
    unittest.main(verbosity=2)
