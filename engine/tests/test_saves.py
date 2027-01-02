"""Saves that are slow, fail, or were taken by an engine that was then killed.

A save (a point) belongs to the machine that it was taken of. The engine must use a good
one again, must never use a failed one, and must count each world once.
"""

import json
import signal
import sqlite3
import unittest
from contextlib import closing

from engine.tests.test_explore import SILENT, Run

NOTHING = {"machine": [], "point": [], "disk": []}


class Saves(unittest.TestCase):
    def begin(self, *programs: str, **environment: str) -> Run:
        run = Run(*programs)
        run.environment |= environment
        self.addCleanup(run.close)
        return run

    def captures(self, run: Run) -> int:
        """How many saves were asked for in the run."""
        return len((run.folder / "captures").read_text())

    def kill(self, run: Run, stage: str) -> None:
        """Runs an engine that kills itself at `stage` (see killed.py)."""
        run.module, run.environment["KILL_AT"] = "engine.tests.killed", stage
        engine = run.engine()
        engine.communicate(timeout=60)
        self.assertEqual(engine.returncode, -signal.SIGKILL)
        run.module = "engine"

    def test_a_save_that_a_killed_engine_had_taken_is_used(self) -> None:
        run = self.begin("two_halves")
        self.kill(run, "Cluster.capture after 1")
        (saved,) = run.left()["point"]
        run.finish("--worlds", "1")
        with closing(sqlite3.connect(run.ledger)) as ledger:
            (points,) = ledger.execute("SELECT points FROM splits WHERE world = 'root'").fetchone()
        self.assertEqual(json.loads(points), [saved["id"]])

    def test_a_save_that_is_slow_to_be_ready_is_waited_for_and_taken_once(self) -> None:
        run = self.begin("two_halves", FAKE_WAITS="5")  # more often than one try asks
        self.assertEqual(run.finish()["passed"], "1")
        self.assertEqual(self.captures(run), 3)  # one for each split
        self.assertEqual(run.left(), NOTHING)

    def test_a_copy_that_can_never_be_saved_stays_unknown(self) -> None:
        run = self.begin("two_halves", FAKE_UNKEPT="1")
        result = run.finish(*SILENT)
        # root:0 goes on in the first machine, which can be saved. Only root:1 is a copy that
        # must be saved itself.
        self.assertEqual((result["passed"], result["failed"], result["unknown"]), ("1/2", "0", "1/2"))
        self.assertEqual(run.worlds()["root:1"]["state"], "running")
        with closing(sqlite3.connect(run.ledger)) as ledger:
            self.assertEqual(ledger.execute("SELECT state, tries FROM worlds WHERE name = 'root:1'"
                                            ).fetchone(), ("silent", 3))
        self.assertEqual(run.left(), NOTHING)

    def test_a_group_with_one_failed_save_keeps_its_exact_result(self) -> None:
        for number in range(3, 7):  # the first two are of machines that never start over
            with self.subTest(number):
                run = self.begin("payer", "shop", FAKE_SLOW=str(number))
                result = run.finish(*SILENT)
                self.assertEqual((result["failed"], result["unknown"]), ("1/3", "0"))
                self.assertEqual(run.left(), NOTHING)

    def test_starting_over_counts_each_world_once(self) -> None:
        run = self.begin("uneven", FAKE_SLOW="2")
        result = run.finish(*SILENT, "--repeat", "1")
        self.assertEqual((result["failed"], result["passed"], result["unknown"]), ("1/6", "5/6", "0"))
        self.assertEqual(run.left(), NOTHING)


if __name__ == "__main__":
    unittest.main()
