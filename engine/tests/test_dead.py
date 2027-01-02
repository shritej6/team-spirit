"""A machine that Virtax gives up ends its world at once, with the words of Virtax.

Without this the engine would wait for the whole time limit of a world, for each of
its tries. The cluster is simulated (`fake_vx.py`, or `Saved` of test_points.py).
"""

import json
import os
import sqlite3
import time
import unittest
import unittest.mock
from contextlib import closing

from engine.cluster import Cluster
from engine.health import stopped_for_good
from engine.tests.test_explore import VX, Run
from engine.tests.test_points import HALF, NOTHING, PASS, conductor

MEMORY = "the host has too little memory for it: it may take 0.13 GiB"
LONG = 30  # seconds that a silent world would take for each of its tries


class Dead(unittest.TestCase):
    def finish(self, **environment: str) -> tuple[Run, dict]:
        """A whole run, which must be over before the time limit of even one try."""
        run = Run("two_halves")
        self.addCleanup(run.close)
        run.environment |= environment
        began = time.monotonic()
        result = run.finish("--world-seconds", str(LONG))
        self.assertLess(time.monotonic() - began, LONG)
        self.assertEqual(run.left(), NOTHING)
        return run, result

    def tries(self, run: Run, world: str) -> tuple[str, int, str]:
        """The state of a world, its number of tries, and the note beside it."""
        with closing(sqlite3.connect(run.ledger)) as ledger:
            return ledger.execute("SELECT state, tries, note FROM worlds WHERE name = ?", (world,)).fetchone()

    def test_a_copy_that_dies_once_runs_again(self) -> None:
        _, result = self.finish(FAKE_DIES="1 2")
        self.assertEqual((result["passed"], result["unknown"]), ("1", "0"))

    def test_a_copy_that_always_dies_is_unknown_with_the_reason(self) -> None:
        run, result = self.finish(FAKE_DIES="1 1000")
        self.assertEqual((result["passed"], result["failed"], result["unknown"]), ("1/4", "0", "3/4"))
        state, tries, note = self.tries(run, "root:1")
        self.assertEqual((state, tries), ("silent", 3))
        self.assertIn("its monitor ended again and again", note)

    def test_a_host_short_of_memory_uses_up_no_try(self) -> None:
        # Five starts die, and a world has three tries.
        _, result = self.finish(FAKE_DIES="1 6", FAKE_DIES_OF=MEMORY)
        self.assertEqual((result["passed"], result["unknown"]), ("1", "0"))

    def test_a_dead_machine_of_the_right_name_is_not_taken_up(self) -> None:
        run = Run("two_halves")
        self.addCleanup(run.close)
        with unittest.mock.patch.dict(os.environ, run.environment | {"FAKE_DIES": "1 2"}):
            cluster = Cluster("x", VX)
            point = cluster.capture(run.machines[0], "root")
            dead = cluster.fork(point, "root:1", again=False)
            self.assertIn(dead, cluster.stopped())
            self.assertNotEqual(cluster.fork(point, "root:1", again=True), dead)
        self.assertNotIn(dead, json.dumps(run.left()))

    def test_a_machine_that_stops_after_its_verdict_changes_nothing(self) -> None:
        one = conductor(self)
        one.answer("first", 0, HALF)
        one.answer("first", 1, PASS)
        one.virtax.gone = {"first": "its command ended"}
        one._look()
        one._pool.shutdown(wait=True)
        self.assertEqual(one.ledger.world("root:0").state, "passed")

    def test_a_machine_that_is_only_being_made_is_not_dead(self) -> None:
        for phase, wanted, dead in (("stopped", "running", False), ("running", "stopped", False),
                                    ("stopped", "stopped", True)):
            with self.subTest(phase=phase, wanted=wanted):
                self.assertEqual(bool(stopped_for_good({"phase": phase, "wanted": wanted})), dead)

    def test_a_machine_that_is_not_listed_yet_is_left_alone(self) -> None:
        one = conductor(self)
        one.answer("first", 0, HALF)
        one.virtax.gone = {"another": "its command ended"}
        one._look()
        one._pool.shutdown(wait=True)
        self.assertEqual(one.ledger.world("root:0").machines, ("first",))


if __name__ == "__main__":
    unittest.main()
