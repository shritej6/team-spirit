"""Groups of which one half is there and the other is not, and removals that do not help."""

import unittest
from unittest import mock

from engine import cluster
from engine.cluster import Cluster, ClusterError, NoRoom
from engine.tests.alone import HALF, Alone, NoVirtax


class Frail(NoVirtax):
    """`there` is what runs. What is `stuck` cannot be removed. A copy of a point in
    `broken` does not start, and every other copy is stuck if `sticky`."""

    def __init__(self, *there: str, stuck: tuple[str, ...] = (), sticky: bool = False,
                 broken: dict[str, ClusterError] | None = None) -> None:
        super().__init__()
        self.there, self.stuck, self.sticky = set(there), set(stuck), sticky
        self.broken = broken or {}
        self.named: dict[str, str] = {}

    def machines(self) -> set[str]:
        return set(self.there)

    def fork(self, point: str, world: str, again: bool) -> str:
        if point in self.broken:
            raise self.broken[point]
        if again and self.named.get(world) in self.there:  # as Cluster does
            return self.named[world]
        made = self.named[world] = super().fork(point, world, again)
        self.there.add(made)
        if self.sticky:
            self.stuck.add(made)
        return made

    def remove(self, machine: str) -> None:
        if machine in self.stuck:
            raise ClusterError(f"{machine} stays")
        super().remove(machine)
        self.there.discard(machine)


class Half(Alone):
    def pair(self, virtax: Frail, **limits: object):
        one = self.conductor("a", "b", **limits)
        one.virtax = virtax
        self.assertEqual(one.answer("a", 0, HALF), "0")
        return one

    def test_a_run_goes_on_beside_half_a_group_that_cannot_be_removed(self) -> None:
        self.pair(Frail("a", "b"))
        later = self.conductor("a", "b", parallel=2, world_seconds=0.2)
        later.virtax = Frail("a", stuck=("a",))
        later.explore()
        stop = later.ledger.last_stop()
        self.assertEqual(stop["reason"], "no result from some")
        self.assertIn("not removed: a", stop["why"])

    def test_half_a_group_that_finds_no_room_and_stays_ends_only_its_world(self) -> None:
        one = self.pair(Frail("a", "b", sticky=True, broken={"point-b": NoRoom("full")}))
        self.assertEqual(self.start(one, "root:1"), ())
        self.assertIsNone(one._error)
        self.assertEqual(one._left, ["copy-1"])
        # It could only start beside its own machine, which has its name.
        self.assertIsNone(one.ledger.likeliest(begun=False))

    def test_half_a_group_does_not_stay_when_the_other_half_never_starts(self) -> None:
        virtax = Frail("a", "b", broken={"point-b": ClusterError("broken")})
        one = self.pair(virtax)
        for left in (1, 1, 0):  # it stays for the next try, and not after the last one
            self.start(one, "root:1")
            self.assertEqual(len(virtax.there - {"a", "b"}), left)
        self.assertIsNone(one.ledger.likeliest(begun=False))  # given up
        self.assertEqual(virtax.copies, 1)


    def test_a_start_that_finds_room_ends_the_wait_for_room(self) -> None:
        virtax = Frail("a", "b", broken={"point-b": NoRoom("full")})
        one = self.pair(virtax)
        self.start(one, "root:1")
        self.assertIsNotNone(one._full_since)
        virtax.broken = {}
        self.assertEqual(len(self.start(one, "root:1")), 2)
        self.assertIsNone(one._full_since)


class Removal(unittest.TestCase):
    def test_a_machine_that_is_removed_and_still_listed_ends_in_an_error(self) -> None:
        asked = []

        def once(_: Cluster, *words: str, **__: object) -> object:
            asked.append(words)
            self.assertLess(len(asked), 100)  # it asks without a pause
            return {"list": {"machines": [{"id": "m"}]}, "get": {"shape": {"devices": []}}}.get(words[1])

        with mock.patch.object(Cluster, "_once", once), mock.patch.object(cluster, "REMOVING", 1), \
                self.assertRaisesRegex(ClusterError, "m .*still"):
            Cluster("run").remove("m")


if __name__ == "__main__":
    unittest.main()
