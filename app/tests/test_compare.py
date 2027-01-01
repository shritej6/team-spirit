"""Before and after: python3 -m unittest discover -t . -s app/tests"""

from __future__ import annotations

import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from app.cluster import ROOT
from app.compare import NotComparable, compare
from app.runs import NotAllowed, Runs


class Comparing(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)

    def killed(self, name: str, steps: list[str], states: str, program: str = "upgrade-before", well: bool = True) -> Path:
        """A run that is killed at each step. `states` has a letter for each future: p, f or s."""
        run = self.folder / name
        run.mkdir()
        full = {"p": "passed", "f": "failed", "s": "silent"}
        with closing(sqlite3.connect(run / "run.db")) as db, db:
            db.execute("CREATE TABLE worlds (name, parent, answer, p, chance, weight, state, note)")
            db.execute("CREATE TABLE machines (machine, world)")
            db.execute("CREATE TABLE splits (world, question)")
            db.execute("INSERT INTO worlds VALUES ('root', NULL, '', '1', 1, '1', 'split', '')")
            db.executemany("INSERT INTO worlds VALUES (?, 'root', ?, '1/9', 0.1, '1/9', ?, '')",
                           [(f"root:{n}", str(n), full[state]) for n, state in enumerate(states)])
        (run / "steps.json").write_text(json.dumps(steps))
        (run / "about.json").write_text(json.dumps({"program": program, "title": name, "began": 1, "failed_to_run": not well}))
        return run

    def kinds(self, old: Path, new: Path) -> dict[str, str]:
        return {row["story"]: row["kind"] for row in compare(old, new)["rows"]}

    def test_steps_are_matched_by_what_they_do(self) -> None:
        old = self.killed("old", ["open", "write", "write", "call"], "ppffp")
        new = self.killed("new", ["open", "write", "call", "check"], "ppppf", "upgrade-now")
        self.assertEqual(self.kinds(old, new), {
            "not killed": "same", "open": "same", "write": "fixed", "write, time 2": "gone", "call": "same", "check": "new"})

    def test_a_future_without_a_result_is_unknown(self) -> None:
        old, new = self.killed("old", ["a", "b"], "pfs"), self.killed("new", ["a", "b"], "psp", "upgrade-now")
        self.assertEqual(self.kinds(old, new), {"not killed": "same", "a": "unknown", "b": "unknown"})

    def test_what_cannot_be_compared_is_refused(self) -> None:
        old = self.killed("old", ["a"], "pf")
        for name, more in (("other", {"program": "vote"}), ("half", {"program": "upgrade-now", "well": False})):
            with self.assertRaises(NotComparable):
                compare(old, self.killed(name, ["a"], "pp", **more))
        with self.assertRaisesRegex(NotComparable, "no record for"):
            compare(old, self.killed("short", ["a", "b"], "pp", "upgrade-now"))

    def test_a_run_alone_has_nothing_to_compare(self) -> None:
        self.killed("old", ["a"], "pf")
        runs = Runs(self.folder, None)
        self.assertFalse(runs.show("old")["comparable"])
        for name in ("old", "none", "../old"):
            with self.assertRaises(NotAllowed):
                runs.compare(name)


class Recorded(unittest.TestCase):
    """The runs in results/app."""

    def counts(self, program: str) -> dict[str, int]:
        [run] = (ROOT / "results/app").glob(f"{program}-[0-9]*")
        return Runs(run.parent, None).compare(run.name)["counts"]

    def test_the_fixed_upgrade(self) -> None:
        found = {"same": 47, "left": 15, "fixed": 6, "gone": 27}
        self.assertEqual(self.counts("upgrade-before"), found)
        self.assertEqual(self.counts("upgrade-now"), found)

    def test_the_payment(self) -> None:
        self.assertEqual(self.counts("pay-before"), {"same": 20, "fixed": 130})
        self.assertEqual(self.counts("pay-usual"), {"same": 123, "fixed": 27})


if __name__ == "__main__":
    unittest.main()
