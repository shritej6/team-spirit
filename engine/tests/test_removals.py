"""What the engine is to remove is gone in the end, or the engine names it.

Virtax can refuse to remove a disk, or its answer can be lost after the removal. The
cluster is simulated, and the engine waits only a second (hasty.py).
"""

import json
import unittest

from engine.tests.test_explore import Run
from engine.tests.test_points import NOTHING


class FromDisk(Run):
    """A run whose first machine has a disk, as a real one has. The disk has no name of the
    engine, which must know it all the same."""

    def _vx(self, *words: str) -> str:
        self.environment["FAKE_BOOT_DISK"] = "1"
        return super()._vx(*words)


class Removals(unittest.TestCase):
    def ended(self, kind: type[Run] = Run, **environment: str) -> tuple[Run, int, str, str]:
        """A run to its end: the run, the engine's exit code, its output and its log."""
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
