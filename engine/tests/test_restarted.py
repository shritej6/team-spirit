"""A guest that restarts its machine: no question is given another question's answer.

A device numbers its questions, and the engine keeps each answer under that number. If
a restarted machine counts from 0 again, it asks a new question under an old number.
The old answer would then be wrong. The engine must refuse, and the world ends as
unknown. The same question under the same number is no fault: the device asks again.
"""

import json
import sqlite3
import unittest
from contextlib import closing
from fractions import Fraction

from engine.conductor import Conductor, Refused
from engine.draws import Model
from engine.tests.alone import HALF, Alone, on

DRAW = {"kind": "draw", "model": "noise"}
NOISE = {"noise": Model((Fraction(1, 1000),) * 2)}


class Restarted(Alone):
    def refused(self, one: Conductor, machine: str, seq: int, question: dict, world: str) -> None:
        """This question is refused, and `world` ends with no verdict."""
        with self.assertRaisesRegex(Refused, "restarted"):
            one.answer(machine, seq, question)
        self.assertEqual(one.ledger.world(world).state, "silent")
        self.assertEqual((one.ledger.totals().failed, one.ledger.totals().passed), (0, 0))

    def test_another_question_under_an_old_number_is_refused(self) -> None:
        one = self.conductor(models=NOISE)
        self.assertEqual(one.answer("m0", 0, HALF), "0")
        self.refused(one, "m0", 0, DRAW, "root:0")

    def test_also_after_the_engine_was_killed(self) -> None:
        self.conductor().answer("m0", 0, HALF)
        self.refused(self.conductor(models=NOISE), "m0", 0, DRAW, "root:0")

    def test_also_in_a_copy(self) -> None:
        one = self.conductor(models=NOISE)
        one.answer("m0", 0, HALF)
        (copy,) = self.start(one, "root:1")
        self.assertEqual(one.answer(copy, 0, HALF), "1")
        with self.assertRaises(Refused):
            one.answer(copy, 0, DRAW)
        self.assertEqual(one.ledger.world("root:1").state, "silent")
        self.assertEqual(one.ledger.world("root:0").state, "running")  # the others go on

    def test_each_kind_of_question_is_kept(self) -> None:
        kinds = (HALF, {"kind": "send", "to": 0, "text": "a"}, {"kind": "send", "to": 0, "text": "b"},
                 {"kind": "receive"}, on("reset", 2), on("gate", "H", 0), on("measure", 0), on("measure", 1))
        one = self.conductor()
        for seq, question in enumerate(kinds):
            one.answer("m0", seq, question)
        for seq, question in enumerate(kinds):
            one.answer("m0", seq, {**question, "machine": "m0", "seq": seq})  # the device asks again
        for seq in range(len(kinds)):
            self.assertFalse(one.ledger.answer("m0", seq).is_to({"kind": "verdict", "result": "pass"}))
        self.refused(one, "m0", 1, kinds[2], one.ledger.of_machine("m0").name)

    def test_a_verdict_stays_when_its_machine_restarts(self) -> None:
        one = self.conductor()
        one.answer("m0", 0, {"kind": "verdict", "result": "pass"})
        with self.assertRaisesRegex(Refused, "has had its verdict"):
            one.answer("m0", 0, HALF)
        self.assertEqual(one.ledger.totals().passed, 1)

    def test_a_group_s_copy_keeps_what_each_machine_asked_last(self) -> None:
        """m1 had asked before the group was saved. In the copy it asks the same again, and
        must hear the same answer."""
        one = self.conductor("m0", "m1")
        word = {"kind": "send", "to": 0, "text": "once"}
        one.answer("m1", 0, word)
        one.answer("m0", 0, on("reset", 1))
        one.answer("m0", 1, on("gate", "H", 0))
        one.answer("m0", 2, on("measure", 0))
        first, second = self.start(one, "root:1")
        self.assertEqual(one.answer(first, 2, on("measure", 0)), "1")
        self.assertEqual(one.answer(second, 0, word), "")
        with self.assertRaises(Refused):
            one.answer(second, 0, {**word, "text": "other"})

    def test_a_ledger_from_before_goes_on_and_keeps_questions_from_then_on(self) -> None:
        """Takes the questions out of a ledger, as an older engine would have written it."""
        one, word = self.conductor(), {"kind": "send", "to": 0, "text": "a"}
        one.answer("m0", 0, word)
        one.answer("m0", 1, HALF)
        one.ledger.close()
        with closing(sqlite3.connect(self.path)) as old:
            old.execute("ALTER TABLE answers DROP COLUMN question")
            (shared,) = old.execute("SELECT shared FROM splits").fetchone()
            shared = json.loads(shared) | {"answers": [[0, ""]]}  # no question beside it
            old.execute("UPDATE splits SET shared = ?", (json.dumps(shared),))
            old.commit()
        now = self.conductor(models=NOISE)
        self.assertEqual([now.answer("m0", 0, word), now.answer("m0", 1, HALF)], ["", "0"])
        (copy,) = self.start(now, "root:1")
        self.assertEqual([now.answer(copy, 0, word), now.answer(copy, 1, HALF)], ["", "1"])
        now.answer("m0", 2, word)
        self.refused(now, "m0", 2, {"kind": "receive"}, "root:0")


if __name__ == "__main__":
    unittest.main()
