"""Both programs of the host from end to end, on a stand-in for Virtax that keeps state:
python3 -m unittest discover -s demo/power/tests"""
import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import power  # noqa: E402
import sleep  # noqa: E402
from virtax import Virtax  # noqa: E402

CUT, NO_START, ANEW = "the kill cuts customers off", "nginx does not start", "copies start anew"


class Stage(unittest.TestCase):
    """Puts the stand-in in the place of Virtax."""

    def begin(self, *faults):
        """Saves a base machine that has these faults, and returns the point."""
        self.virtax = Virtax(*faults)
        self.virtax.replace(self)
        self.base = self.virtax.begin()
        self.cluster = power.Machines("test")
        return self.cluster.capture(self.base, "base")


class Fates(Stage):
    def step(self, *faults):
        """{(age, fate): its row} of one step."""
        point = self.begin(*faults)
        rows = power.one_step(self.cluster, point, "now", 1, "a step")
        self.assertEqual(len(rows), 6)
        return {(row["age"], row["fate"]): row for row in rows}

    def states(self, rows):
        return {fate: {row["state"] for (_, one), row in rows.items() if one == fate} for fate in ("kill", "power")}

    def test_a_good_step_passes_both_and_leaves_only_the_base(self):
        self.assertEqual(self.states(self.step()), {"kill": {"passed"}, "power": {"passed"}})
        self.assertEqual(list(self.virtax.machines), [self.base])
        self.assertEqual([point["name"] for point in self.virtax.points.values()], [self.cluster._name(f"base@{self.base}")])

    def test_each_save_is_as_old_as_its_row_says(self):
        rows = self.step()
        self.assertEqual(sorted({age for age, _ in rows}), list(power.AGES))
        for age, found in zip(power.AGES, self.virtax.ages, strict=True):
            self.assertAlmostEqual(age, found, delta=0.5)

    def test_a_fault_that_only_the_kill_shows_fails_only_the_kill(self):
        self.assertEqual(self.states(self.step(CUT)), {"kill": {"failed"}, "power": {"passed"}})

    def test_a_fault_that_only_the_power_cut_shows_fails_only_the_power_cut(self):
        rows = self.step(NO_START)
        self.assertEqual(self.states(rows), {"kill": {"passed"}, "power": {"failed"}})
        self.assertIn("nginx does not start: no events", rows[0, "power"]["words"])

    def test_a_copy_that_lost_its_memory_gives_no_verdict_of_the_kill(self):
        rows = self.step(ANEW)
        self.assertEqual(self.states(rows), {"kill": {"unknown"}, "power": {"passed"}})
        self.assertIn("did not keep its memory", rows[0, "kill"]["words"])

    def test_a_step_that_is_never_held_is_unknown_after_all_its_tries(self):
        point, tried = self.begin(), []

        def held(*words):
            tried.append(words[-1])
            raise power.Broken("no answer")
        with mock.patch.object(power, "held", held):
            rows = power.one_step(self.cluster, point, "now", 1, "a step")
        self.assertEqual(tried, [f"now 1, try {number}" for number in range(1, power.TRIES + 1)])
        self.assertEqual({(row["age"], row["fate"]): (row["state"], row["words"]) for row in rows},
                         {(age, fate): ("unknown", "no answer") for age in power.AGES for fate in ("kill", "power")})


class CleanUp(Stage):
    """A point that cannot be removed takes no verdict with it, and is no good end."""

    def whole(self, *faults):
        """One whole run of power.py: (its rows, the error that ended it, what it said of errors)."""
        self.begin(*faults)
        with tempfile.TemporaryDirectory() as folder, contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()) as said:
            steps = Path(folder) / "now.steps"
            steps.write_text('["a step"]')
            ended = None
            try:
                power.main(folder, self.base, "now", steps, parallel="1")
            except (SystemExit, power.ClusterError) as error:
                ended = error
            rows = [json.loads(line) for line in (Path(folder) / "now-1.jsonl").read_text().splitlines()]
        return rows, ended, said.getvalue()

    def test_a_good_run_ends_well(self):
        rows, ended, said = self.whole()
        self.assertEqual(([row["state"] for row in rows], ended, said), (["passed"] * 12, None, ""))
        self.assertFalse([row for row in rows if "left_over" in row])

    def test_the_verdicts_stay_the_point_is_named_and_the_run_ends_with_an_error(self):
        for fault in ("points stay", "points stay at first"):
            with self.subTest(fault):
                rows, ended, said = self.whole(fault)
                self.assertEqual([row["state"] for row in rows], ["passed"] * 12)
                self.assertIsNotNone(ended)
                left = {row["left_over"] for row in rows if "left_over" in row}
                self.assertEqual(len(left), 6 if fault == "points stay" else 1)
                for point in left:
                    self.assertRegex(point, r"^point-\d+$")
                    self.assertIn(f"left over: point {point}: ", said)
                if fault == "points stay":
                    self.assertLessEqual(left, set(self.virtax.points))


class Asleep(Stage):
    def held(self, way, *faults):
        """One machine of sleep.py that is held for 10 seconds."""
        point = self.begin(*faults)
        return sleep.one(self.cluster, point, "a world", "now", 1, way, 10)

    def test_the_machine_hibernates_for_as_long_as_the_row_says(self):
        passed, _, facts = self.held("hibernate")
        self.assertTrue(passed)
        self.assertEqual((facts["phase_then"], len(self.virtax.slept)), ("hibernated", 1))
        self.assertAlmostEqual(self.virtax.slept[0], 10, delta=0.5)

    def test_a_plain_pause_lasts_as_long_and_nothing_hibernates(self):
        passed, _, facts = self.held("pause")
        self.assertTrue(passed)
        self.assertEqual((facts.get("phase_then"), self.virtax.slept), (None, []))
        self.assertAlmostEqual(self.virtax.awake[0], 10, delta=0.5)

    def test_a_machine_that_lost_its_memory_gives_no_verdict(self):
        with self.assertRaisesRegex(power.Broken, "did not keep its memory"):
            self.held("hibernate", ANEW)


if __name__ == "__main__":
    unittest.main()
