"""Worlds of several machines that send each other messages.

A group is split and copied together. So its machines must be saved at moments that
agree: no message may be lost or doubled. The programs are in guest.py, and the
expected rates follow from their chances.
"""

import os
import random
import time
import unittest
from fractions import Fraction

from engine.tests.test_explore import Run

NOTHING = {"machine": [], "point": [], "disk": []}


class Groups(unittest.TestCase):
    def begin(self, *programs: str, spread: float = 0.05) -> Run:
        """A run of one machine for each program. Their saves begin up to `spread` seconds apart."""
        run = Run(*programs)
        run.environment["FAKE_SPREAD"] = str(spread)
        self.addCleanup(run.close)
        return run

    def ends(self, run: Run, failed: str, worlds: int) -> None:
        """The run has this exact failure rate, this many worlds with a verdict, and leaves nothing."""
        result = run.finish()
        self.assertEqual((result["failed"], result["unknown"]), (failed, "0"))
        over = [world for world in run.worlds().values() if world["state"] in ("passed", "failed")]
        self.assertEqual(len(over), worlds)
        self.assertEqual(run.left(), NOTHING)

    def test_teleportation_between_two_machines(self) -> None:
        self.ends(self.begin("sender", "receiver"), "0", 4)

    def test_a_correction_left_out_fails_a_quarter(self) -> None:
        self.ends(self.begin("sender", "wrong_receiver"), "1/4", 6)

    def test_a_lost_reply_has_a_payment_taken_twice(self) -> None:
        self.ends(self.begin("payer", "shop"), "1/3", 4)
        self.ends(self.begin("payer", "careful_shop"), "0", 4)

    def test_two_that_ask_at_the_same_time(self) -> None:
        self.ends(self.begin("judge", "tosser", "tosser"), "1/2", 4)

    def test_no_message_is_lost_or_doubled_by_a_copy(self) -> None:
        self.ends(self.begin("in_order", "counter", "coins"), "0", 4)

    def test_that_test_notices_an_engine_that_does_not_hold_the_others(self) -> None:
        run = self.begin("in_order", "counter", "coins", spread=0.2)
        run.module = "engine.tests.unfrozen"
        result = run.finish("--world-seconds", "2")
        # The machines that were never copied pass. Copies miss messages, and
        # count wrongly or wait for ever.
        self.assertIn("passed", result["worlds"])
        self.assertNotEqual(result["passed"], "1")

    def test_a_machine_cannot_touch_or_invent_what_is_not_its_own(self) -> None:
        for program in ("thief", "forger"):
            result = self.begin(program, "idle").finish()
            self.assertEqual((result["failed"], result["unknown"]), ("0", "1"))

    def test_an_engine_killed_at_any_moment_leaves_the_exact_result(self) -> None:
        """SEED repeats the moments of the kills. A failed test prints its seed."""
        seed = int(os.environ.get("SEED", random.randrange(1 << 32)))
        chance = random.Random(seed)
        with self.subTest(seed=seed):
            run = self.begin("payer", "shop", spread=0.3)
            for _ in range(12):
                engine = run.engine()
                time.sleep(chance.uniform(0.05, 0.8))
                engine.kill()
                engine.communicate()
            self.ends(run, str(Fraction(1, 3)), 4)


    def test_groups_that_start_at_once_do_not_hold_the_room_that_the_others_need(self) -> None:
        for programs in (("sender", "receiver"), ("judge", "tosser", "tosser")):
            with self.subTest(programs):
                run = self.begin(*programs)
                run.environment["FAKE_ROOM"] = str(len(programs))  # for one group at a time
                # Two groups that each hold half of the room would wait for each other.
                result = run.finish("--world-seconds", "8")
                self.assertEqual((result["unknown"], result["stopped"]["reason"]), ("0", "all explored"))
                self.assertEqual(run.left(), {"machine": [], "point": [], "disk": []})

    def test_a_group_too_large_for_the_room_is_given_up_and_leaves_nothing(self) -> None:
        run = self.begin("sender", "receiver")
        run.environment["FAKE_ROOM"] = "1"
        result = run.finish("--world-seconds", "2")
        self.assertEqual((result["failed"], result["unknown"]), ("0", "3/4"))
        self.assertEqual(run.left(), {"machine": [], "point": [], "disk": []})

if __name__ == "__main__":
    unittest.main()
