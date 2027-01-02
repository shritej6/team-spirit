"""A folder without a report must not pass: then nothing was tried.
Run: python3 -m unittest discover -s demo/live/tests"""
import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import summary  # noqa: E402


class NoReport(unittest.TestCase):
    def test_an_empty_folder_is_a_failure_and_is_named(self):
        with tempfile.TemporaryDirectory() as folder, contextlib.redirect_stdout(io.StringIO()) as said:
            self.assertTrue(summary.check(folder))
        self.assertIn(f"there is no report in {folder}", said.getvalue())


if __name__ == "__main__":
    unittest.main()
