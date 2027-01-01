"""What is to be removed is gone in the end, or is named. The cluster is simulated."""

import json
import unittest

from engine.tests.test_explore import Run
from engine.tests.test_points import NOTHING


class FromDisk(Run):
    """Its first machine has a disk of its own, which has no name of ours."""

    def _vx(self, *words: str) -> str:
        self.environment["FAKE_BOOT_DISK"] = "1"
        return super()._vx(*words)


class Removals(unittest.TestCase):
    def ended(self, kind: type[Run] = Run, **environment: str) -> tuple[Run, int, str, str]:
        run = kind("two_halves")
        self.addCleanup(run.close)
        run.module = "engine.tests.hasty"
        run.environment |= environment
        engine = run.engine()
        out, said = engine.communicate(timeout=60)
        return run, engine.returncode, out, said

    def test_a_disk_that_was_refused_at_first_is_removed(self) -> None:
        run, code, out, said = self.ended(FromDisk, FAKE_REFUSES="1")
        self.assertEqual((code, json.loads(out)["passed"]), (0, "1"), said)
        self.assertEqual(run.left(), NOTHING, said)

    def test_a_disk_of_the_first_machine_that_stays_is_named(self) -> None:
        run, code, out, said = self.ended(FromDisk, FAKE_REFUSES="100000")
        self.assertEqual((code, json.loads(out)["passed"]), (0, "1"), said)
        (first,) = [disk["id"] for disk in run.left()["disk"] if disk["name"] == "of the user"]
        self.assertIn(first, [line for line in said.splitlines() if "still holds" in line][-1])

    def test_a_removal_whose_answer_was_lost_is_no_error(self) -> None:
        for kind in ("point", "disk"):
            with self.subTest(kind):
                run, code, out, said = self.ended(FromDisk, FAKE_UNHEARD=kind)
                self.assertEqual((code, json.loads(out)["stopped"]["why"]), (0, "nothing is unknown"), said)
                self.assertEqual(run.left(), NOTHING, said)


if __name__ == "__main__":
    unittest.main()
