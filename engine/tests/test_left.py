"""What an engine leaves behind, in the cluster and in its ledger.

A saved machine (a point) must go after the last try of its last world, and not before.
A machine must not start from a disk whose copy is not ready. A question in the ledger
must be readable when it is short, and must take little room when it is long.
"""

import sqlite3
import unittest
from contextlib import closing
from unittest import mock

from engine.cluster import Cluster, ClusterError
from engine.records import PLAIN, plain
from engine.tests.alone import HALF, Alone


class Points(Alone):
    def given_up(self, tries: int) -> list[str]:
        """The points that are removed when the one copy has been silent `tries` times."""
        one, removed = self.conductor(tries=3), []  # three tries for each world
        one.virtax.forget = removed.append
        self.assertEqual(one.answer("m0", 0, HALF), "0")
        one.answer("m0", 1, {"kind": "verdict", "result": "pass"})
        for _ in range(tries):
            self.assertTrue(self.start(one, "root:1"))
            one._end_silent(one.ledger.world("root:1"), "it was silent")
        one._pool.shutdown(wait=True)
        return removed

    def test_the_point_of_a_silent_copy_goes_after_its_last_try_and_not_before(self) -> None:
        self.assertEqual(self.given_up(2), [])
        self.path = self.path.with_name("another.db")
        self.assertEqual(self.given_up(3), ["point-m0"])


class Disks(unittest.TestCase):
    def test_a_machine_is_made_only_of_a_disk_that_is_whole(self) -> None:
        """`once` stands for `vx`. It knows a copied disk as whole only after `disk wait`."""
        whole = {"disk-0"}

        def once(_: Cluster, *words: str, **__: object) -> dict:
            match words[:2]:
                case ("point", "get"):
                    return {"disks": [{"name": "boot", "disk": "disk-0"}]}
                case ("disk", "copy"):
                    return {"id": "disk-1"}
                case ("disk", "wait"):
                    whole.add(words[2])
                case ("machine", "create"):
                    if words[2] not in whole:
                        raise ClusterError("the disk is not ready")
                    return {"id": "m1"}
            return {}

        with mock.patch.object(Cluster, "_once", once):
            self.assertEqual(Cluster("run").fork("point", "root:1", again=False), "m1")


class Questions(Alone):
    def test_a_short_question_can_be_read_in_the_ledger_and_a_long_one_takes_no_more_room(self) -> None:
        one = self.conductor()
        for seq, text in enumerate(("short", "x" * 100_000)):
            one.answer("m0", seq, {"kind": "send", "to": 0, "text": text} if seq else HALF)
        with closing(sqlite3.connect(self.path)) as ledger:
            kept = [question for (question,) in ledger.execute("SELECT question FROM answers ORDER BY seq")]
        self.assertEqual(kept[0], '{"kind": "measure", "of": 2, "one": 1}')
        self.assertEqual(len(kept[1]), 64)  # the SHA-256 of the long question

    def test_who_asks_is_no_part_of_a_question_and_a_chance_is_none_on_a_register(self) -> None:
        self.assertEqual(plain(HALF | {"machine": "a", "seq": 1}), plain(HALF | {"machine": "b", "seq": 1}))
        measured = HALF | {"qubit": 2}
        self.assertEqual(plain(measured), plain(measured | {"one": 3, "of": 7}))
        self.assertNotEqual(plain(measured), plain(measured | {"qubit": 1}))
        longest = PLAIN - len(plain({"text": ""}))
        self.assertEqual([len(plain({"text": "x" * count})) for count in (longest, longest + 1)], [PLAIN, 64])


if __name__ == "__main__":
    unittest.main()
