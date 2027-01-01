"""A run in which nothing ended must not pass as one that agrees."""
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "all-ended.sh"


class AllEnded(unittest.TestCase):
    def ask(self, asked, **worlds):
        with tempfile.NamedTemporaryFile("w", suffix=".json") as result:
            result.write(json.dumps({"worlds": worlds}))
            result.flush()
            return subprocess.run([SCRIPT, result.name, str(asked)], capture_output=True, text=True)

    def test_all_with_a_verdict_pass(self):
        self.assertEqual(self.ask(5, passed=3, failed=2, split=1).returncode, 0)

    def test_none_or_too_few_with_a_verdict_fail_and_are_named(self):
        for worlds in ({"silent": 1}, {}, {"passed": 4, "silent": 1}):
            done = self.ask(5, **worlds)
            self.assertEqual(done.returncode, 1, worlds)
            self.assertIn("FAIL: not each of 5 worlds", done.stderr)


if __name__ == "__main__":
    unittest.main()
