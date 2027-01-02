"""The checker runs recorded futures of the upgrade again, on a real nginx
without Virtax. Needs root: run scripts/test-shield.sh. All futures of both
shields take longer: scripts/repeat-upgrade.sh.

A future is one upgrade, killed just before one of its steps. The record says the
step ("answer") and how it ended ("state"). The checker must reach the same end."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import linux
from bench import HOME, SHIELD

ROOT = SHIELD.parent
PACKAGE = ROOT / "results/evidence/upgrade-now"
PROGRAM = ROOT / "checker/upgrade.py"


@linux.only
class Repeat(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def check(self, answer, state=None, steps=None):
        """The exit code and report for one recorded future. `state` and `steps` replace what was recorded."""
        lines = (PACKAGE / "records.jsonl").read_text().splitlines()
        record = next(one for one in map(json.loads, lines) if one["answer"] == str(answer))
        records, known = self.folder / "records", self.folder / "steps"
        records.write_text(json.dumps(record | ({"state": state} if state else {})) + "\n")
        known.write_text(json.dumps(steps) if steps else (PACKAGE / "steps.json").read_text())
        done = subprocess.run(
            [sys.executable, "-m", "checker", "--json", "--models", PACKAGE / "models.json", records, "--",
             sys.executable, "-B", PROGRAM, "now", known, self.folder / "log"],
            cwd=ROOT, capture_output=True, text=True)
        return done.returncode, json.loads(done.stdout)

    def log(self):
        return [json.loads(line) for line in (self.folder / "log").read_text().splitlines()]

    def test_a_recorded_future_ends_the_same(self):
        code, report = self.check(20)
        self.assertEqual((code, report["repeated"]), (0, 1))
        self.assertEqual([(one["answer"], one["state"]) for one in self.log()], [("20", "passed")] * 2)
        self.assertIn("killed before step 20", self.log()[0]["note"])

    def test_a_changed_verdict_is_found(self):
        code, report = self.check(20, state="failed")
        self.assertEqual((code, report["differs"]), (1, ["root:20"]))

    def test_other_steps_are_not_the_same_future(self):
        """It must not agree, and not disagree either: nothing was compared."""
        steps = json.loads((PACKAGE / "steps.json").read_text())
        code, report = self.check(20, steps=[*steps[:10], "another step", *steps[11:]])
        self.assertEqual((code, report["repeated"], report["differs"]), (2, 0, []))
        self.assertFalse((self.folder / "log").exists())

    def test_it_leaves_nothing_behind(self):
        def seen():                       # what a future could leave: processes and files
            running = subprocess.run(["pgrep", "-f", "/run/upgrade/"], capture_output=True, text=True).stdout
            return running, sorted(HOME.glob("*")), Path("/run/upgrade").exists()
        before = seen()
        self.check(0)
        self.assertEqual(seen(), before)
        self.assertEqual((before[0], before[2]), ("", False))

    def test_it_shares_no_code_with_the_engine(self):
        done = subprocess.run(
            [sys.executable, "-B", "-c", "import sys, checker.upgrade, checker.__main__;"
             "print([name for name in sys.modules if name.split('.')[0] == 'engine'])"],
            cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(done.stdout, "[]\n", done.stderr)


if __name__ == "__main__":
    unittest.main()
