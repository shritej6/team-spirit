"""The limits on what one guest can ask of its host, from `engine.limits`.

A program in a machine may be broken or hostile. What goes over a limit is refused with
a clear reason, and ends only the world of that program, as unknown. The other worlds
go on. This file also tests that the shared register in memory is the one in the ledger.
"""

import random
import unittest
from fractions import Fraction
from unittest import mock

from engine.conductor import Conductor, Refused
from engine.limits import MESSAGE_BYTES, MESSAGES, STEPS, Stop
from engine.register import Register
from engine.tests.alone import HALF, Alone, on


def word(text: str) -> dict:
    """A message to machine 0."""
    return {"kind": "send", "to": 0, "text": text}


class Messages(Alone):
    def refused(self, one: Conductor, seq: int, text: str) -> None:
        """This message is refused, and its world ends as unknown with the reason beside it."""
        with self.assertRaisesRegex(Refused, "messages wait|bytes of messages"):
            one.answer("m0", seq, word(text))
        world = one.ledger.world("root")
        self.assertEqual(world.state, "silent")
        self.assertIn("messages", one.ledger._db.execute("SELECT note FROM worlds").fetchone()[0])

    def test_too_many_that_wait_are_refused(self) -> None:
        one = self.conductor("m0", "m1")
        for seq in range(MESSAGES):
            one.answer("m0", seq, word("x") | {"to": seq % 2})  # of the whole group, not of each
        self.refused(one, MESSAGES, "x")

    def test_too_many_bytes_that_wait_are_refused(self) -> None:
        one, text = self.conductor(), "é" * 2048  # 4,096 bytes, the longest that a device takes
        for seq in range(MESSAGE_BYTES // 4096):
            one.answer("m0", seq, word(text))
        self.refused(one, MESSAGE_BYTES // 4096, "x")

    def test_those_that_were_received_count_no_more(self) -> None:
        one = self.conductor()
        for turn in range(MESSAGES + 5):
            one.answer("m0", 2 * turn, word("x"))
            self.assertEqual(one.answer("m0", 2 * turn + 1, {"kind": "receive"}), "x")

    def test_other_worlds_have_their_own_count(self) -> None:
        one = self.conductor()
        for seq in range(MESSAGES - 1):
            one.answer("m0", seq, word("x"))
        one.answer("m0", MESSAGES - 1, HALF)
        (copy,) = self.start(one, "root:1")
        for machine in ("m0", copy):
            self.assertEqual(one.answer(machine, MESSAGES, word("x")), "")


class Given(Alone):
    def test_a_qubit_goes_to_any_machine_of_the_group_and_to_no_other(self) -> None:
        for to, known in ((0, True), (1, True), (2, False), (-1, False)):
            self.path = self.path.with_name(f"{to}.db")
            one = self.conductor("m0", "m1")
            one.answer("m0", 0, on("reset", 1))
            if known:
                self.assertEqual(one.answer("m0", 1, on("give", 0, to)), "")
                continue
            with self.assertRaisesRegex(Refused, f"there is no machine {to}"):
                one.answer("m0", 1, on("give", 0, to))


class Steps(Alone):
    def test_too_many_on_one_register_are_refused(self) -> None:
        one = self.conductor()
        one.answer("m0", 0, on("reset", 1))
        # As if 4,999 steps had been taken. To take them would be slow.
        one._registers.of(one.ledger.world("root")).steps = STEPS - 1
        one.answer("m0", 1, on("gate", "H", 0))
        with self.assertRaisesRegex(Refused, f"over {STEPS} steps"):
            one.answer("m0", 2, on("gate", "H", 0))

    def test_a_step_without_its_qubit_is_refused_and_not_asked_again_for_ever(self) -> None:
        one = self.conductor()
        one.answer("m0", 0, on("reset", 1))
        for word in ("measure", "give", "gate", "reset"):
            with self.subTest(word), self.assertRaises(Refused):
                one.answer("m0", 1, on(word))

    def test_a_gate_does_not_repeat_all_that_came_before_it(self) -> None:
        """Counted and not timed: a busy computer makes any time longer."""
        one = self.conductor()
        with mock.patch.object(one.ledger, "steps", wraps=one.ledger.steps) as read:
            one.answer("m0", 0, on("reset", 10))
            for seq in range(1, 241):
                one.answer("m0", seq, on("gate", "H", seq % 10))
        self.assertEqual(read.call_count, 1)

    def test_the_register_in_memory_is_the_one_that_the_ledger_makes(self) -> None:
        """Equal to the last bit, through gates, measurements, copies and a new engine. All
        machines get the same questions. At some of them the worlds split, and the copies
        start here as the engine would start them."""
        chance = random.Random(5)
        one = self.conductor()
        one.answer("m0", 0, on("reset", 4))
        machines = ["m0"]
        for seq in range(1, 60):
            gate = chance.choice("HXYZST")
            question = (on("gate", gate, chance.randrange(4)) if seq % 12 else
                        on("measure", chance.randrange(4)) if seq % 24 else HALF)
            if seq % 5 == 0:
                question = on("gate", "CX", *chance.sample(range(4), 2))
            for machine in machines:
                one.answer(machine, seq, question)
            if seq in (12, 24, 36):
                for world in [world.name for world in one.ledger._worlds("state = 'planned'")]:
                    machines += self.start(one, world)
                    one.answer(machines[-1], seq, question)
                    self.same(one)
        self.same(one)
        self.assertGreater(len(machines), 2)
        again = self.conductor()
        for world in one.ledger.running():
            self.assertEqual(again._registers.of(world)._state, one._registers.of(world)._state)

    def same(self, one: Conductor) -> None:
        """The register of each running world is in memory, and is what its steps in the ledger make."""
        for world in one.ledger.running():
            self.assertIn(world.machines[0], one._registers._used, "it was made again")
            made = Register(one.ledger.steps(world.machines[0]))
            had = one._registers.of(world)
            self.assertEqual((had._state, had._holder, had.steps), (made._state, made._holder, made.steps))

    def test_what_has_ended_is_not_kept_in_memory(self) -> None:
        one = self.conductor()
        for seq, question in enumerate((on("reset", 1), on("gate", "H", 0), on("measure", 0))):
            one.answer("m0", seq, question)
        (copy,) = self.start(one, "root:1")
        self.assertEqual((len(one._registers._used), len(one._registers._saved)), (2, 1))
        for machine in ("m0", copy):
            one.answer(machine, 3, {"kind": "verdict", "result": "pass"})
        self.assertEqual((one._registers._used, one._registers._saved), ({}, {}))


class Narrow(Alone):
    def test_exactly_as_much_unknown_as_allowed_is_narrow_enough(self) -> None:
        one = self.conductor("m", unknown=Fraction(1, 2))
        one.answer("m", 0, HALF)
        one.answer("m", 1, {"kind": "verdict", "result": "pass"})
        self.assertEqual(one.ledger.totals().unknown, Fraction(1, 2))
        self.assertEqual(one._why_over(), Stop.NARROW)


if __name__ == "__main__":
    unittest.main()
