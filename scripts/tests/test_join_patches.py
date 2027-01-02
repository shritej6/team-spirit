"""Tests scripts/join-patches.sh on small repositories: a patch that clashes with one before
it is left out and named, and one that is not there yet is waited for."""
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def git(folder, *words):
    identity = ("-c", "user.name=t", "-c", "user.email=t@localhost")
    return subprocess.run(["git", "-C", folder, *identity, *words], check=True, capture_output=True, text=True).stdout


class Join(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.virtax, self.ours = Path(folder.name) / "virtax", Path(folder.name) / "ours"
        for home in (self.virtax, self.ours):
            home.mkdir()
            git(home, "init", "-q", "-b", "main")
        (self.virtax / "log.rs").write_text("one\n")
        git(self.virtax, "add", ".")
        git(self.virtax, "commit", "-qm", "base")
        base = git(self.virtax, "rev-parse", "HEAD").strip()
        for name in ("scripts", "virtax/patches", "virtax/change"):
            (self.ours / name).mkdir(parents=True)
        shutil.copy(ROOT / "scripts/join-patches.sh", self.ours / "scripts")
        shared = (ROOT / "scripts/change-patches.sh").read_text().splitlines()
        lines = [f"PINNED={base}" if line.startswith("PINNED=") else line for line in shared]
        (self.ours / "scripts/change-patches.sh").write_text("\n".join(lines) + "\n")
        self.patch("0001-old.patch", "one", "two", "virtax/patches")
        (self.ours / "virtax/change/owners.txt").write_text("0010-a.patch a\n0011-b.patch b\n0012-c.patch c\n")
        git(self.ours, "add", ".")
        git(self.ours, "commit", "-qm", "base")

    def patch(self, name, old, new, folder="virtax/change"):
        text = f"diff --git a/log.rs b/log.rs\n--- a/log.rs\n+++ b/log.rs\n@@ -1 +1 @@\n-{old}\n+{new}\n"
        (self.ours / folder / name).write_text(text)

    def branch(self, name, patch, old, new):
        git(self.ours, "checkout", "-q", "-b", name, "main")
        self.patch(patch, old, new)
        git(self.ours, "add", ".")
        git(self.ours, "commit", "-qm", name)
        git(self.ours, "checkout", "-q", "main")

    def test_a_clash_is_named_and_the_others_are_taken(self):
        self.branch("a", "0010-a.patch", "two", "three")
        self.branch("b", "0011-b.patch", "two", "four")  # made before a, which changed that line
        done = subprocess.run(["bash", self.ours / "scripts/join-patches.sh", self.virtax], capture_output=True, text=True)
        self.assertEqual(done.returncode, 1, done.stderr)
        self.assertIn("taken    0010-a.patch of a", done.stdout)
        self.assertIn("refused  0011-b.patch of b", done.stdout)
        self.assertIn("waits    0012-c.patch: there is no branch c", done.stdout)
        self.assertEqual([path.name for path in (self.ours / "virtax/change").glob("*.patch")], ["0010-a.patch"])
        self.assertEqual(git(self.virtax, "status", "--porcelain"), "")


if __name__ == "__main__":
    unittest.main()
