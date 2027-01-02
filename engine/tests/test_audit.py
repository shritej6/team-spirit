"""Faults that a review of the whole engine found on 1 January 2027, one test for each.

They are about rounding in the simulated register, work that goes on after the engine
was stopped, and saved machines (points) that were never removed.
"""

import time
import unittest
from unittest import mock

from engine.conductor import Conductor
from engine.register import ONE, Register
from engine.tests.alone import HALF, Alone, NoVirtax


class Rounding(unittest.TestCase):
    def test_thousands_of_gates_do_not_make_a_certain_qubit_uncertain(self) -> None:
        """Each gate rounds a little, so the sum of all chances moves away from 1. `chance`
        must divide by that sum. H twice changes nothing, so the right answer is known."""
        for name, certain in (("X", ONE), (None, 0)):
            steps = [["reset", 0, 1]] + ([["gate", 0, name, 0]] if name else [])
            register = Register(steps + [["gate", 0, "H", 0]] * 4000)
            self.assertEqual(register.chance(0), certain)


class Slow(NoVirtax):
    """A cluster where a start takes 0.3 s, and that knows its points. `at_work` counts the
    starts that have not ended."""

    def __init__(self) -> None:
        super().__init__()
        self.kept: set[str] = set()
        self.at_work = 0

    def capture(self, machine: str, world: str) -> str:
        self.kept.add(point := super().capture(machine, world) + world)
        return point

    def points(self) -> set[str]:
        return set(self.kept)

    def forget(self, point: str) -> None:
        self.kept.discard(point)

    def fork(self, point: str, world: str, again: bool) -> str:
        self.at_work += 1
        time.sleep(0.3)
        self.at_work -= 1
        return super().fork(point, world, again)


class Stopped(Alone):
    """Gives the tests below an engine on a `Slow` cluster."""

    def slow(self, **limits: object) -> tuple[Conductor, Slow]:
        one, virtax = self.conductor(**limits), Slow()
        one.virtax = virtax
        return one, virtax


class Ends(Stopped):
    def test_an_engine_that_is_stopped_has_nothing_more_at_work(self) -> None:
        """After this the engine lets go of its lock on the ledger, and another may begin."""
        one, virtax = self.slow()
        one.answer("m0", 0, HALF)
        with mock.patch.object(one, "_watch", side_effect=[None, KeyboardInterrupt]):
            with self.assertRaises(KeyboardInterrupt):
                one.explore()
        self.assertEqual((virtax.copies, virtax.at_work), (1, 0))

    def test_a_wait_for_room_that_ends_just_now_does_not_end_the_run(self) -> None:
        """The wait ends while the engine looks for a world to start. That look found none,
        and the engine must look once more and not end. `late` makes this moment happen."""
        one, virtax = self.slow(world_seconds=0.2, tries=1)
        one.answer("m0", 0, HALF)
        begin, calls = one._begin_next, []

        def late() -> bool:
            calls.append(begun := begin())
            if len(calls) == 1:
                one._full_until = 0
            return begun

        one._full_until = time.monotonic() + 60
        one.answer("m0", 1, {"kind": "verdict", "result": "pass"})
        with mock.patch.object(one, "_begin_next", late):
            one.explore()
        self.assertEqual(virtax.copies, 1)


class Points(Stopped):
    def nested(self, **limits: object) -> tuple[Conductor, Slow, str]:
        """One question was asked. Its first world, root:0, has ended. The other, root:1, runs
        in `copy`, so the point is still needed."""
        one, virtax = self.slow(**limits)
        one.answer("m0", 0, HALF)
        one.answer("m0", 1, {"kind": "verdict", "result": "pass"})
        (copy,) = self.start(one, "root:1")
        return one, virtax, copy

    def settle(self, one: Conductor) -> None:
        """Waits until all that the engine gave to its threads is done."""
        one._pool.shutdown(wait=True)

    def test_a_point_goes_when_its_last_answer_was_listed_late(self) -> None:
        one, virtax, copy = self.nested(parallel=1)
        # As with an error model whose list of answers has not been read to its end.
        one.ledger._db.execute("UPDATE splits SET whole = 0")
        one._listings["root"] = iter(())  # nobody knows yet that there is no third answer
        one.answer(copy, 1, {"kind": "verdict", "result": "pass"})
        self.assertEqual(len(virtax.kept), 1)
        one._list_more()
        self.settle(one)
        self.assertEqual(virtax.kept, set())

    def test_an_engine_that_goes_on_forgets_what_the_one_before_it_could_not(self) -> None:
        one, virtax, copy = self.nested()
        with mock.patch.object(virtax, "forget"):  # killed before it could
            one.answer(copy, 1, {"kind": "verdict", "result": "pass"})
            self.settle(one)
        self.assertEqual(len(virtax.kept), 1)
        two = self.conductor()
        two.virtax = virtax
        two._take_up()
        self.settle(two)
        self.assertEqual(virtax.kept, set())

    def test_a_point_that_is_needed_stays(self) -> None:
        one, virtax = self.slow()
        one.answer("m0", 0, HALF)
        one._list_more()
        two = self.conductor()
        two.virtax = virtax
        two._take_up()
        self.settle(two)
        self.assertEqual(len(virtax.kept), 1)


if __name__ == "__main__":
    unittest.main()
