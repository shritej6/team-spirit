"""Tests scripts/keep-times.py on a small checkout: a file that changed must never get its
old time back, because cargo would then keep an old program without a word."""
import importlib.util
import contextlib
import io
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
# The name of the script has a hyphen, so `import` cannot load it.
SPEC = importlib.util.spec_from_file_location("keep_times", ROOT / "scripts/keep-times.py")
times = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(times)
OLD, NEW = 10**18, 2 * 10**18


class Times(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)
        subprocess.run(["git", "init", "-q", self.home], check=True)
        for name in ("target", "a", "b"):
            (self.home / name).mkdir()
        for name in ("a/one.rs", "a/two.rs", "b/three.rs"):
            (self.home / name).write_text(name)
        self.stage()
        self.set_all(OLD)
        times.save(self.home)
        self.set_all(NEW)  # as a fresh checkout has it

    def stage(self):
        subprocess.run(["git", "-C", self.home, "add", "-A", "a", "b"], check=True)

    def set_all(self, when):
        for path in (*self.home.glob("[ab]"), *self.home.glob("[ab]/*")):
            os.utime(path, ns=(when, when))

    def restored(self):
        """Whether each path has its old time after `restore`."""
        with contextlib.redirect_stderr(io.StringIO()):
            times.restore(self.home)
        paths = ("a", "b", "a/one.rs", "a/two.rs", "b/three.rs")
        return {name: (self.home / name).stat().st_mtime_ns == OLD for name in paths if (self.home / name).exists()}

    def test_files_that_are_the_same_get_their_old_time(self):
        self.assertTrue(all(self.restored().values()))

    def test_a_changed_file_and_its_folder_stay_new(self):
        (self.home / "a/one.rs").write_text("changed")
        os.utime(self.home / "a/one.rs", ns=(NEW, NEW))
        self.assertEqual(self.restored(), {"a": False, "a/one.rs": False, "a/two.rs": True, "b": True, "b/three.rs": True})

    def test_a_folder_that_lost_or_got_a_file_stays_new(self):
        (self.home / "a/two.rs").unlink()
        (self.home / "b/four.rs").write_text("new")
        self.stage()
        self.set_all(NEW)
        self.assertEqual(self.restored(), {"a": False, "a/one.rs": True, "b": False, "b/three.rs": True})

    def test_without_a_kept_build_nothing_changes(self):
        (self.home / times.NOTE).unlink()
        self.assertFalse(any(self.restored().values()))


if __name__ == "__main__":
    unittest.main()
