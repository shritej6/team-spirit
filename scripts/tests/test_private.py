"""Tests that scripts/check.sh finds a private file that Git would publish.

Each test makes a small repository with a copy of the check, and adds one file with a
private name or a private content. The keys here are not real.
"""
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


class Private(unittest.TestCase):
    def setUp(self):
        made = tempfile.TemporaryDirectory()
        self.addCleanup(made.cleanup)
        self.repository = Path(made.name) / "repository"
        (self.repository / "scripts").mkdir(parents=True)
        for name in ("check.sh", "check-code.py"):
            shutil.copy(ROOT / "scripts" / name, self.repository / "scripts" / name)
        tool = Path(made.name) / "shellcheck"  # the real one looks for folders that are not here
        tool.write_text("#!/bin/sh\n")
        tool.chmod(0o755)
        self.env = {**os.environ, "PATH": f"{made.name}:{os.environ['PATH']}"}
        subprocess.run(["git", "init", "-q", self.repository], check=True)

    def check(self, name, text="x\n"):
        """What the checks say when Git knows this file too."""
        path = self.repository / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        subprocess.run(["git", "add", "-f", "."], cwd=self.repository, check=True)
        done = subprocess.run(["bash", "scripts/check.sh"], cwd=self.repository, env=self.env, capture_output=True, text=True)
        path.unlink()
        return done.returncode, done.stderr

    def test_a_file_that_anyone_may_read_passes(self):
        self.assertEqual(self.check("notes.txt"), (0, ""))

    def test_a_private_file_is_found_by_its_name(self):
        for name in (".env", "app/.env.local", "api-key", "a.pem", "tls.key", ".virtax-state/disk", ".local-cluster/a", "known_hosts"):
            with self.subTest(name):
                code, said = self.check(name)
                self.assertEqual(code, 1)
                self.assertIn(f"private files are tracked: {name}", said)

    def test_a_key_or_an_organization_is_found_by_what_the_file_says(self):
        # In two parts: this file is checked too.
        for text in ("org-" + "0123abcd-4567-89ab", "-----BEGIN " + "PRIVATE KEY-----", "-----BEGIN RSA " + "PRIVATE KEY-----"):
            with self.subTest(text):
                code, said = self.check("notes.txt", text + "\n")
                self.assertEqual(code, 1)
                self.assertIn("an org id or private key is in: notes.txt", said)


if __name__ == "__main__":
    unittest.main()
