"""Many saved points: a full storage pool, a save that never ends, and old points.

With no room in its storage pool, Virtax waits without an end and without an error. So
the engine must set the end itself and say why. It must also remove each point that no
world needs any more. The class `Full` has whole runs on the simulated cluster of
fake_vx.py. The class `Needed` calls the engine directly.
"""

import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from engine.conductor import Conductor
from engine.health import GIB, Saves, is_short, room
from engine.ledger import Ledger, Totals
from engine.limits import Limits
from engine.records import World
from engine.tests.test_explore import Run

NOTHING = {"machine": [], "point": [], "disk": []}
HALF = {"kind": "measure", "one": 1, "of": 2}
PASS = {"kind": "verdict", "result": "pass"}
FAIL = {"kind": "verdict", "result": "fail"}
RARE = {"kind": "measure", "one": 1, "of": 50}
# A short limit for one save, and a long one for a world.
QUICK = ("--save-seconds", "2", "--world-seconds", "30")


class Full(unittest.TestCase):
    def begin(self, program: str, **environment: object) -> Run:
        run = Run(program)
        run.environment |= {name: str(value) for name, value in environment.items()}
        self.addCleanup(run.close)
        return run

    def explore(self, run: Run, *more: str) -> tuple[int, dict, str]:
        """A whole run: the engine's exit code, its totals and its log. Fails if it does not end."""
        engine = run.engine(*more)
        try:
            out, said = engine.communicate(timeout=40)
        except subprocess.TimeoutExpired:
            engine.kill()
            engine.communicate()
            self.fail("the run stood still")
        self.assertTrue(out, f"no result was printed: {said}")
        return engine.returncode, json.loads(out), said

    def test_a_full_pool_stops_the_run_with_its_reason(self) -> None:
        """The pool has 20 pieces of 64 MiB, which is 1.25 GiB. A quarter is held back."""
        run = self.begin("endless", FAKE_PIECES=20)
        code, result, said = self.explore(run, *QUICK)
        self.assertEqual(code, 1, said)
        self.assertEqual(result["stopped"]["reason"], "infrastructure failed")
        for words in ("did not end in 2 s", "0.0 of 1.2 GiB free", "0.3 GiB"):
            self.assertIn(words, result["stopped"]["why"])
        self.assertEqual((result["failed"], result["passed"], result["unknown"]), ("0", "0", "1"))
        self.assertEqual(run.left(), NOTHING)
        self.assertEqual(run.report(), result)
        self.assertNotIn("run the same command to go on", said)

    def test_one_late_save_ends_a_run_only_when_the_pool_is_full(self) -> None:
        self.assertTrue(Saves(parallel=4).late(full=True))
        self.assertFalse(Saves(parallel=4).late(full=False))

    def test_a_pool_is_full_when_only_what_is_held_back_is_left(self) -> None:
        for used, full in ((17, False), (18, True), (24, True)):
            said = {"reserve": 6 * GIB, "volumes": [{"size": str(24 * GIB), "used": str(used * GIB)}]}
            with self.subTest(used=used):
                self.assertEqual(room(said, 3)[0], full)

    def test_a_run_whose_points_are_gone_ends_at_once_when_it_goes_on(self) -> None:
        run = self.begin("endless", FAKE_PIECES=20)
        self.explore(run, *QUICK)
        self.assertTrue({"planned", "running"}.isdisjoint(run.report()["worlds"]))
        code, again, said = self.explore(run, *QUICK)
        self.assertEqual((code, again["unknown"]), (0, "1"), said)
        self.assertEqual(again["stopped"]["reason"], "no result from some")

    def test_a_save_that_never_ends_is_taken_again(self) -> None:
        run = self.begin("uneven", FAKE_HANGS="4 5")
        code, result, said = self.explore(run, *QUICK)
        self.assertEqual((code, result["failed"], result["unknown"]), (0, "1/6", "0"), said)
        self.assertIn("did not end in 2 s", said)
        self.assertEqual(run.left(), NOTHING)

    def test_saves_that_all_never_end_stop_the_run(self) -> None:
        run = self.begin("endless", FAKE_HANGS="6 1000")  # with much room in the pool
        code, result, said = self.explore(run, *QUICK, "--parallel", "2")
        self.assertEqual((code, result["unknown"]), (1, "1"), said)
        self.assertEqual(result["stopped"]["reason"], "infrastructure failed")
        # One more than run at once, and one that waited beside it.
        self.assertIn(said.count(" was not saved: "), (3, 4))
        self.assertEqual(run.left(), NOTHING)

    def test_a_save_that_waits_for_room_ends_once_there_is_some(self) -> None:
        for program, pieces in (("two_halves", 4), ("uneven", 6)):  # not enough for all at once
            with self.subTest(program):
                roomy = self.begin(program).finish()
                code, result, said = self.explore(self.begin(program, FAKE_PIECES=pieces),
                                                  "--save-seconds", "20")
                self.assertEqual(code, 0, said)
                for part in ("failed", "passed", "unknown"):
                    self.assertEqual(result[part], roomy[part])


class Saved:
    """Stands for `engine.cluster.Cluster` where only the order of events matters.

    It knows which points there are, and fails when a copy starts from one that is gone.
    `gone` has the machines that Virtax gave up, and `few` says that room is short."""

    def __init__(self) -> None:
        self.points: set[str] = set()
        self.gone: dict[str, str] = {}
        self.few = False

    def stopped(self) -> dict[str, str]:
        return self.gone

    def short(self) -> bool:
        return self.few

    def capture(self, machine: str, world: str) -> str:
        self.points.add(world)
        return world

    def fork(self, point: str, world: str, again: bool) -> str:
        assert point in self.points, f"{world} starts from a point that is gone"
        return f"of {world.split('#')[0]}"

    def forget(self, point: str) -> None:
        self.points.discard(point)

    def machines(self) -> set[str]:
        return set()

    def remove(self, machine: str) -> None:
        pass


def conductor(test: unittest.TestCase) -> Conductor:
    """An engine on a new ledger that begins with the machine `first`, and on `Saved`."""
    folder = tempfile.TemporaryDirectory()
    test.addCleanup(folder.cleanup)
    ledger = Ledger(Path(folder.name) / "run.db")
    test.addCleanup(ledger.close)
    ledger.begin("first")
    return Conductor(ledger, Saved(), {}, Limits(parallel=3))


class Needed(unittest.TestCase):
    def copy(self, conductor: Conductor) -> None:
        """Starts the next world, and waits until it runs."""
        with conductor._changed:
            self.assertTrue(conductor._begin_next())
            self.assertTrue(conductor._changed.wait_for(lambda: all(
                world.machines for world in conductor.ledger.running()), 10))

    def kept(self, conductor: Conductor) -> set[str]:
        """The points that are there once the engine has done all its work."""
        conductor._pool.shutdown(wait=True)
        return conductor.virtax.points

    def test_a_point_goes_when_the_last_world_from_it_is_saved_itself(self) -> None:
        one = conductor(self)
        self.assertEqual(one.answer("first", 0, HALF), "0")
        self.copy(one)
        self.assertEqual(one.answer("of root:1", 1, PASS), "")
        self.assertEqual(one.virtax.points, {"root"})  # root:0 would start from it again
        one.answer("first", 1, HALF)
        self.assertEqual(self.kept(one), {"root:0"})

    def history(self, ledger: Ledger, world: World) -> list[str]:
        """What a world was answered, from its last answer back to its first."""
        answers = []
        while world.parent is not None:
            answers.append(world.answer)
            world = ledger.world(world.parent)
        return answers

    def deep(self, few: bool) -> tuple[Totals, int]:
        """Plays a whole tree, one world at a time: a world ends at its second "1", or after 9
        questions. Returns the totals, and the most points that were needed at once. With
        `few` the engine believes that room is short, and starts the newest world next."""
        one, most = conductor(self), 0
        one.virtax.few = few
        one._look()
        world = one.ledger.world("root")
        while world:
            answers = self.history(one.ledger, world)
            (machine,) = world.machines
            if answers.count("1") < 2 and len(answers) < 9:
                one.answer(machine, len(answers), RARE)
                kept = [split for split in one.ledger.splits() if not one.ledger.settled(split.world)]
                most = max(most, len(kept))
            else:
                one.answer(machine, len(answers), PASS if answers.count("1") < 2 else FAIL)
                if one.ledger.likeliest(begun=False):
                    self.copy(one)
            world = next(iter(one.ledger.running()), None)
        return one.ledger.totals(), most

    def test_with_little_room_fewer_points_are_kept_for_the_same_result(self) -> None:
        (roomy, many), (short, few) = self.deep(few=False), self.deep(few=True)
        self.assertEqual(roomy, short)
        self.assertEqual(short.unknown, 0)
        self.assertLess(few, many / 2)

    def test_room_is_short_long_before_the_pool_is_full(self) -> None:
        for used, short in ((2, False), (3, True), (24, True)):
            said = {"reserve": 6 * GIB, "volumes": [{"size": 24 * GIB, "used": used * GIB}]}
            with self.subTest(used=used):
                self.assertEqual(is_short(said), short)


if __name__ == "__main__":
    unittest.main()
