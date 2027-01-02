"""What chip.prepare says to a wrong call: one clear line, and an exit code other than 0."""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


class Wrong(unittest.TestCase):
    def prepare(self, *args: str) -> tuple[int, list[str], str]:
        done = subprocess.run([sys.executable, "-m", "chip.prepare", *args], cwd=ROOT,
                              capture_output=True, text=True, timeout=60)
        return done.returncode, done.stderr.splitlines(), done.stdout

    def test_too_few_arguments_give_the_usage(self):
        self.assertEqual(self.prepare(), (2, ["usage: python3 -m chip.prepare RECORDING FOLDER"], ""))

    def test_a_recording_that_is_not_there_is_named_in_one_line(self):
        with tempfile.TemporaryDirectory() as folder:
            code, said, printed = self.prepare(f"{folder}/none", f"{folder}/out")
        self.assertEqual((code, len(said), printed), (1, 1, ""))
        self.assertIn(f"{folder}/none", said[0])


if __name__ == "__main__":
    unittest.main()
