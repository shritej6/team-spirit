"""Tests `engine convergence`, which tells how F, P and U moved during a run.

F is the chance that is known to fail, P the chance that is known to pass, and U the
rest, which is unknown. Most tests write a small ledger by hand, so each step is
known. One uses a whole run, and one the recorded ledgers of an older engine.
"""

import json
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing
from fractions import Fraction as F
from pathlib import Path

from engine.convergence import convergence
from engine.ledger import Ledger
from engine.records import Asked, Split
from engine.tests.test_explore import ROOT, Run

QUESTION = {"kind": "draw", "model": "x"}
PASS = {"kind": "verdict", "result": "pass"}


class Convergence(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "run.db"

    def split_in_three(self, *more: tuple[str, F]) -> Ledger:
        """A ledger with one question and three answers. root:a has 1/2 and goes on in the
        machine `first`. root:b has 1/3 and root:c 1/6, and neither has begun."""
        ledger = Ledger(self.path)
        self.addCleanup(ledger.close)
        ledger.begin("first")
        ledger.split(ledger.world("root"), Split("root", 0, QUESTION, ("point",), 3, True),
                     more or [("a", F(1, 2)), ("b", F(1, 3)), ("c", F(1, 6))])
        return ledger

    def start(self, ledger: Ledger, name: str, machine: str) -> None:
        """Writes that the world `name` runs in `machine`."""
        ledger.starting(ledger.world(name))
        ledger.started(ledger.world(name), (machine,), ledger.split_of("root"))

    def shares(self) -> list[tuple[F, F, F]]:
        """(failed, passed, unknown) after each step, as exact fractions."""
        points = convergence(self.path)["points"]
        return [tuple(F(point[share]) for share in ("failed", "passed", "unknown"))
                for point in points]

    def test_each_verdict_moves_its_exact_chance(self) -> None:
        ledger = self.split_in_three()
        ledger.verdict(ledger.world("root:a"), Asked("first", 1, PASS), True, "", 1)
        self.start(ledger, "root:b", "second")
        ledger.verdict(ledger.world("root:b"), Asked("second", 1, PASS), False, "", 1)
        found = convergence(self.path)
        moved = list(dict.fromkeys(self.shares()))
        self.assertEqual(moved, [(F(0), F(0), F(1)), (F(0), F(1, 2), F(1, 2)),
                                 (F(1, 3), F(1, 2), F(1, 6))])
        last = found["points"][-1]
        self.assertEqual([last[count] for count in ("begun", "ended", "ended_failed")], [2, 2, 1])
        self.assertEqual((last["failure_rate_at_least"], last["failure_rate_at_most"]), (1 / 3, 0.5))

    def test_a_world_without_a_verdict_never_counts_as_passed(self) -> None:
        ledger = self.split_in_three()
        ledger.again(ledger.world("root:a"), "said nothing", 0)
        self.start(ledger, "root:b", "second")
        # Here a verdict counts only when two runs give the same one.
        ledger.verdict(ledger.world("root:b"), Asked("second", 1, PASS), True, "", 2)
        self.start(ledger, "root:b", "third")
        ledger.verdict(ledger.world("root:b"), Asked("third", 1, PASS), False, "", 2)  # another
        self.assertEqual(ledger.world("root:b").state, "unstable")
        self.assertEqual(set(self.shares()), {(F(0), F(0), F(1))})
        last = convergence(self.path)["points"][-1]
        self.assertEqual([last[count] for count in ("begun", "ended", "ended_failed")], [2, 2, 0])

    def test_outcomes_that_are_not_listed_stay_unknown(self) -> None:
        ledger = self.split_in_three(("a", F(1, 2)), ("b", F(1, 3)))  # 1/6 has no record
        ledger.verdict(ledger.world("root:a"), Asked("first", 1, PASS), True, "", 1)
        self.start(ledger, "root:b", "second")
        ledger.verdict(ledger.world("root:b"), Asked("second", 1, PASS), True, "", 1)
        self.assertEqual(self.shares()[-1], (F(0), F(5, 6), F(1, 6)))

    def test_times_are_those_of_the_changes(self) -> None:
        ledger = self.split_in_three()
        ledger.verdict(ledger.world("root:a"), Asked("first", 1, PASS), True, "", 1)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("UPDATE moves SET at = 1000 + 0.25 * n")
        found = convergence(self.path)
        self.assertEqual(found["began"], 1000.25)
        seconds = [point["seconds"] for point in found["points"]]
        self.assertEqual(seconds, [0.25 * n for n in range(len(seconds))])

    def test_a_change_that_is_undone_leaves_no_time(self) -> None:
        ledger = self.split_in_three()
        before = convergence(self.path)
        ledger.verdict(ledger.world("root:a"), Asked("first", 1, PASS), True, "", 1)
        with self.assertRaises(sqlite3.IntegrityError):  # the same answer twice
            self.start(ledger, "root:b", "second")
            ledger.verdict(ledger.world("root:b"), Asked("first", 1, PASS), True, "", 1)
        self.assertEqual(self.shares()[-1], (F(0), F(1, 2), F(1, 2)))
        self.assertGreater(len(self.shares()), len(before["points"]))

    def test_a_real_run_closes_in_on_its_exact_rate(self) -> None:
        """A run in two parts. At each step the exact rate lies in the range F to F + U, and
        the range never grows. At the end it is that rate alone."""
        run = Run("noisy")
        self.addCleanup(run.close)
        run.finish("--worlds", "4")
        result = run.finish()
        done = subprocess.run([sys.executable, "-m", "engine", "convergence", "--ledger", run.ledger],
                              cwd=ROOT, check=True, capture_output=True, text=True)
        found, exact = json.loads(done.stdout), F(result["failed"])
        low, high, before = F(0), F(1), 0.0
        for point in found["points"]:
            failed, passed, unknown = (F(point[key]) for key in ("failed", "passed", "unknown"))
            self.assertEqual(failed + passed + unknown, 1)
            self.assertTrue(low <= failed <= exact <= failed + unknown <= high)
            self.assertGreaterEqual(point["seconds"], before)
            low, high, before = failed, failed + unknown, point["seconds"]
        self.assertEqual((low, high), (exact, exact))
        last = found["points"][-1]
        self.assertEqual((last["begun"], last["ended"], found["worlds_without_a_time"]), (16, 16, 0))
        self.assertEqual([one["reason"] for one in found["explorations"]],
                         ["futures used up", "all explored"])

    def test_a_ledger_from_before_has_its_last_state_and_no_time(self) -> None:
        """Recorded ledgers that have no times. Reading one must make no file beside it."""
        for recorded in sorted((ROOT / "results/app").glob("*/run.db")):
            with self.subTest(recorded.parent.name):
                found = convergence(recorded)
                (point,) = found["points"]
                self.assertEqual((found["began"], point["seconds"]), (None, None))
                shutil.copy(recorded, self.path)
                with closing(sqlite3.connect(self.path)) as db:
                    db.execute("PRAGMA journal_mode = DELETE")
                ledger = Ledger(self.path)  # the engine of today opens it too
                totals = ledger.totals()
                self.assertIsNone(ledger.last_stop())
                ledger.close()
                self.assertEqual((point["failed"], point["passed"], point["unknown"]),
                                 tuple(map(str, (totals.failed, totals.passed, totals.unknown))))
                self.assertEqual(len(list(recorded.parent.glob("run.db-*"))), 0)


if __name__ == "__main__":
    unittest.main()
