"""An engine killed at each stage of its work ends as an undisturbed one does."""

import signal
import unittest

from engine.tests.test_explore import SILENT_IF_ONCE, Run

NOTHING = {"machine": [], "point": [], "disk": []}
SAVE = ("Ledger.freeze before 1", "Ledger.freeze after 1", "Cluster.capture before 2",
        "Cluster.capture after 1", "Cluster.capture after 2")
SPLIT = ("Ledger.split before 1", "Ledger.split after 1", "Ledger.split after 2")
LIST = ("Ledger.more before 1", "Ledger.more after 1", "Ledger.more after 2")
START = ("Ledger.starting before 1", "Ledger.starting after 1", "Cluster.fork before 1",
         "Cluster.fork after 1", "Ledger.started before 2", "Ledger.started after 2")
VERDICT = ("Ledger.verdict before 1", "Ledger.verdict after 1", "Ledger.verdict before 3",
           "Ledger.verdict after 3")
CLEAN = ("Cluster.remove before 1", "Cluster.remove after 2", "Cluster.forget before 1",
         "Cluster.forget after 1", "Cluster.clear before 1", "Cluster.clear after 1")
AGAIN = ("Ledger.again before 1", "Ledger.again after 1", "Ledger.again before 3",
         "Ledger.again after 3")
TALK = ("Ledger.send after 1", "Ledger.send before 2", "Ledger.receive before 2",
        "Ledger.receive after 2")


class Stages(unittest.TestCase):
    def ended(self, run: Run, *more: str) -> tuple:
        result = run.finish(*more)
        self.assertEqual(run.left(), NOTHING)
        states = {name: world["state"] for name, world in run.worlds().items()}
        return result["failed"], result["passed"], result["unknown"], result["worlds"], states

    def begin(self, *programs: str) -> Run:
        run = Run(*programs)
        self.addCleanup(run.close)
        return run

    def killed(self, programs: tuple[str, ...], stage: str, *more: str) -> tuple:
        run = self.begin(*programs)
        run.module = "engine.tests.killed"
        run.environment["KILL_AT"] = stage
        engine = run.engine(*more)
        engine.communicate(timeout=60)
        self.assertEqual(engine.returncode, -signal.SIGKILL, "the stage was never reached")
        run.module = "engine"
        return self.ended(run, *more)

    def each(self, programs: tuple[str, ...], stages: tuple[str, ...], *more: str) -> None:
        undisturbed = self.ended(self.begin(*programs), *more)
        for stage in stages:
            with self.subTest(stage):
                self.assertEqual(self.killed(programs, stage, *more), undisturbed)

    def test_killed_while_it_saves(self) -> None:
        self.each(("uneven",), SAVE)

    def test_killed_while_it_splits(self) -> None:
        self.each(("uneven",), SPLIT)

    def test_killed_while_it_lists_more_patterns(self) -> None:
        self.each(("noisy",), LIST)

    def test_killed_while_it_starts_a_copy(self) -> None:
        self.each(("uneven",), START)

    def test_killed_at_a_verdict(self) -> None:
        self.each(("uneven",), VERDICT)

    def test_killed_at_a_verdict_that_must_come_again(self) -> None:
        self.each(("noisy",), VERDICT, "--repeat", "1")

    def test_killed_while_it_cleans_up(self) -> None:
        self.each(("uneven",), CLEAN)

    def test_killed_when_a_silent_copy_is_given_up(self) -> None:
        self.each(("mute",), AGAIN, *SILENT_IF_ONCE)

    def test_killed_while_it_saves_a_group(self) -> None:
        self.each(("payer", "shop"), (*SAVE, *SPLIT))

    def test_killed_while_it_starts_a_group(self) -> None:
        self.each(("payer", "shop"), (*START, *VERDICT))

    def test_killed_while_a_group_sends_messages(self) -> None:
        self.each(("payer", "shop"), TALK)


if __name__ == "__main__":
    unittest.main()
