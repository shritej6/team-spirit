"""Rules that a small change of the engine could break with no other test to
notice: scripts/test-the-tests.sh makes such changes."""

import socket
import struct
import threading
import unittest
from fractions import Fraction

from engine.cluster import Cluster
from engine.conductor import Refused
from engine.limits import QUESTION_BYTES
from engine.records import Split
from engine.register import ONE, Register
from engine.server import receive
from engine.tests.alone import HALF, Alone

PASS = {"kind": "verdict", "result": "pass"}
ONCE = {"kind": "send", "to": 0, "text": "once"}


class Rules(Alone):
    def test_y_turns_the_phase_as_y_does(self) -> None:
        """H Y H on 0 gives 1 for certain. With X in the place of Y it gives 0."""
        steps = [["reset", 0, 1], *(["gate", 0, name, 0] for name in "HYH")]
        self.assertEqual(Register(steps).chance(0), ONE)

    def test_a_question_that_is_too_long_is_refused_before_it_is_read(self) -> None:
        here, there = socket.socketpair()
        self.addCleanup(here.close)
        there.sendall(struct.pack("<I", QUESTION_BYTES + 1))
        there.close()
        with self.assertRaisesRegex(ValueError, "too long"):
            receive(here)

    def test_a_removed_machine_takes_its_disks_with_it(self) -> None:
        cluster, asked, there = Cluster("x"), [], [{"m0"}, set()]
        cluster.machines = lambda: there.pop(0)
        cluster._once = lambda *words, **_: asked.append(words)
        cluster.remove("m0")
        self.assertIn(("machine", "remove", "m0", "--disks", "all"), asked)

    def test_the_likeliest_world_runs_first(self) -> None:
        ledger = self.conductor().ledger
        children = [(str(part), Fraction(part, 10)) for part in (1, 2, 4, 3)]
        ledger.split(ledger.world("root"), Split("root", 0, {"kind": "draw"}, ("point",), 4, True), children)
        order = []
        while world := ledger.likeliest(begun=False):
            order.append(world.answer)
            ledger.starting(world)
        self.assertEqual(order, ["4", "3", "2"])  # the first machine goes on as 1

    def test_a_measurement_at_no_chance_is_refused(self) -> None:
        for one in (0, 2, 3, -1):
            with self.subTest(one), self.assertRaises(Refused):
                self.conductor()._outcomes({"kind": "measure", "one": one, "of": 2})

    def test_a_verdict_that_is_neither_pass_nor_fail_is_refused(self) -> None:
        one = self.conductor()
        with self.assertRaises(Refused):
            one.answer("m0", 0, {"kind": "verdict", "result": "perhaps"})
        self.assertEqual(one.ledger.totals().unknown, 1)

    def test_a_power_cut_loses_no_answer_that_was_given(self) -> None:
        ledger = self.conductor().ledger
        self.assertEqual(ledger._db.execute("PRAGMA synchronous").fetchone(), (2,))

    def test_a_machine_that_asks_after_its_verdict_is_told_so_and_does_not_wait(self) -> None:
        one, said = self.conductor(), []
        one.answer("m0", 0, PASS)

        def ask() -> None:
            try:
                one.answer("m0", 1, HALF)
            except Refused as refused:
                said.append(str(refused))

        asks = threading.Thread(target=ask, daemon=True)
        asks.start()
        asks.join(5)
        self.assertEqual(said, ["this world has had its verdict"])
        self.assertEqual(one.ledger.totals().passed, 1)


class Group(Alone):
    def split_and_start(self) -> tuple:
        """m1 has sent a word, and is saved before it hears that it did. Then m0 tosses a coin."""
        one = self.conductor("m0", "m1")
        self.assertEqual(one.answer("m1", 0, ONCE), "")
        one.answer("m0", 0, HALF)
        return one, *self.start(one, "root:1")

    def test_a_copy_that_sends_again_what_was_sent_doubles_no_message(self) -> None:
        one, first, second = self.split_and_start()
        self.assertEqual(one.answer(second, 0, ONCE), "")
        self.assertEqual(one.ledger.waiting_messages(one.ledger.world("root:1")), (1, 4))
        self.assertEqual(one.answer(first, 1, {"kind": "receive"}), "once")

    def test_a_group_that_lost_one_machine_starts_over_at_once(self) -> None:
        one, first, _ = self.split_and_start()
        one.virtax.machines = lambda: {first, "m0", "m1"}
        one._take_up()
        self.assertEqual(one.ledger.world("root:1").state, "planned")


if __name__ == "__main__":
    unittest.main()
