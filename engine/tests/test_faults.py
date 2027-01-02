"""Faults that a review found. Each lost a result, or a future (a copy), without need.

They are about exact chances with many digits, a crash between two writes, an engine
that goes on from an old ledger, and which failed starts count as a try.
"""

import threading
import unittest
from fractions import Fraction

from engine.cluster import ClusterError, NoRoom
from engine.draws import Model
from engine.ledger import Ledger
from engine.tests.alone import HALF, Alone


class Crash(Exception):
    """Stands for a power cut between two writes."""


class Faults(Alone):
    def test_a_chance_of_many_thousand_digits_is_recorded(self) -> None:
        """300 errors of 1/1000, as in a small surface code: the exact chance
        passes Python's limit of 4,300 digits at the fifth draw."""
        one = self.conductor(models={"noise": Model((Fraction(1, 1000),) * 300)})
        for seq in range(6):
            self.assertEqual(one.answer("m0", seq, {"kind": "draw", "model": "noise"}), "none")
        weight = one.ledger.of_machine("m0").weight
        self.assertEqual(weight, Fraction(999, 1000) ** 1800)
        self.assertIn(str(weight.denominator), one.ledger._db.execute(
            "SELECT weight FROM worlds WHERE name = ?", (one.ledger.of_machine("m0").name,)).fetchone()[0])

    def test_a_crash_while_a_world_is_planned_again_freezes_it_for_nobody(self) -> None:
        one = self.conductor()
        one.answer("m0", 0, HALF)
        (copy,) = self.start(one, "root:1")
        one.ledger.freeze(one.ledger.world("root:1"), copy)  # it was being saved, and is given up
        real = one.ledger._db

        class Dies:
            """The database, which fails at the second of the two writes."""

            def execute(self, sql: str, *more: object) -> object:
                if sql.startswith("DELETE FROM freezes"):
                    raise Crash
                return real.execute(sql, *more)

        one.ledger._db = Dies()
        with self.assertRaises(Crash):
            one.ledger.again(one.ledger.world("root:1"), "silent", 3)
        one.ledger._db = real
        after = Ledger(self.path)
        self.addCleanup(after.close)
        world = after.world("root:1")
        self.assertEqual((world.state, after.frozen_by(world)), ("running", copy))  # neither write is there

    def test_going_on_removes_no_machine_that_is_just_being_split(self) -> None:
        """Inside `split` the machine is in no world for a moment. Whoever looks
        then, on the same connection, must wait."""
        one = self.conductor()
        one.virtax.machines = lambda: {"m0"}
        add, inside, looked = one.ledger._add, threading.Event(), threading.Event()

        def slow(*words: object) -> None:
            inside.set()
            looked.wait(0.5)
            add(*words)

        one.ledger._add = slow
        asks = threading.Thread(target=one.answer, args=("m0", 0, HALF))
        asks.start()
        self.assertTrue(inside.wait(30))
        real = one.ledger.ended
        one.ledger.ended = lambda: (real(), looked.set())[0]
        one._take_up()
        asks.join()
        self.assertEqual(one.ledger.world("root:0").machines, ("m0",))
        self.assertEqual(one.virtax.removed, [])

    def failing(self, *errors: Exception) -> tuple:
        """An engine whose first starts fail with these errors, one for each, and then succeed.
        Also a list with one entry for each start: whether it asked to look for an earlier one."""
        one, asked, left = self.conductor(world_seconds=100), [], list(errors)
        one.answer("m0", 0, HALF)
        fork = one.virtax.fork

        def start(point: str, world: str, again: bool) -> str:
            asked.append(again)
            if left:
                raise left.pop(0)
            return fork(point, world, again)

        one.virtax.fork = start
        return one, asked

    def test_waiting_for_room_uses_up_no_try(self) -> None:
        fault = ClusterError("one short fault")
        one, asked = self.failing(*[NoRoom("full")] * 4, fault, fault)
        for _ in range(6):
            self.assertEqual(self.start(one, "root:1"), ())
            self.assertEqual(one.ledger.world("root:1").state, "planned")
        self.assertEqual(self.start(one, "root:1"), ("copy-1",))
        # What came of an earlier start is looked for each time, also after a wait.
        self.assertEqual(asked, [False] + [True] * 6)

    def test_a_kill_of_the_engine_uses_up_no_try(self) -> None:
        fault = ClusterError("one short fault")
        one, asked = self.failing(fault, fault)
        for _ in range(4):
            one.ledger.starting(one.ledger.world("root:1"))
            one._take_up()
        for state in ("planned", "planned", "running"):
            self.start(one, "root:1")
            self.assertEqual(one.ledger.world("root:1").state, state)

    def test_a_start_that_always_fails_is_tried_three_times(self) -> None:
        one, asked = self.failing(*[ClusterError("no")] * 9)
        while one.ledger.world("root:1").state == "planned":
            self.start(one, "root:1")
        self.assertEqual((one.ledger.world("root:1").state, len(asked)), ("silent", 3))


if __name__ == "__main__":
    unittest.main()
