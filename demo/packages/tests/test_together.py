"""What together.py counts and checks. A good run is made first, and each test then
changes one thing in it. Run: python3 -m unittest discover -s demo/packages/tests"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import together  # noqa: E402


class Together(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder, self.rows = Path(folder.name), {}
        for how in (*together.REAL, *together.PLANTED):
            (self.folder / f"{how}-1.steps").write_text('{"all": ["a"], "chosen": [["a", 1]]}')
            for age in together.AGES:
                for fate in together.FATES[age]:
                    self.row(how, 1, age, fate)
        for how in together.REAL:
            self.row(how, 0, 0, "restart")
        self.row("config", 1, 8, "kill", "failed", "nginx does not start before the repair", healthy=True)
        self.row("config", 1, 8, "power", "failed", "nginx does not start before the repair")
        self.row("page", 1, 0, "kill", "failed", "a new customer while the server runs on: 8 times wrong page")
        self.row("status", 1, 0, "kill", "failed", "nginx is not installed; after the second update not every package is new")

    def row(self, how, number, age, fate, state="passed", words="nothing is lost", healthy=False, notes=()):
        """Puts one machine into the run, or takes the place of the one that is there."""
        self.rows[how, number, age, fate] = {
            "how": how, "number": number, "age": age, "fate": fate, "step": "a", "time": 1, "state": state, "words": words,
            "facts": {"notes": list(notes), "looks_healthy_and_will_not_start": healthy}}

    def said(self):
        for how in (*together.REAL, *together.PLANTED):
            lines = [json.dumps(row) + "\n" for row in self.rows.values() if row["how"] == how]
            (self.folder / f"{how}-1.jsonl").write_text("".join(lines))
        return together.summarize(self.folder)

    def broken(self):
        """The names of the checks that failed."""
        return [name for name, good in self.said()["checks"].items() if not good]

    def test_a_whole_run_is_right(self):
        self.assertEqual(self.broken(), [])

    def test_a_loss_in_a_real_update_is_a_result_and_is_shown(self):
        self.row("apt", 1, 8, "power", "failed", "nginx does not start before the repair: x")
        said = self.said()
        self.assertTrue(said["ok"])
        self.assertEqual([(one["fate"], one["state"]) for one in said["not_passed"]], [("power", "failed")])
        self.assertEqual(said["differ"][0]["power"], ["failed"])
        (row,) = [one for one in said["instants"] if (one["how"], one["age"]) == ("apt", 8)]
        self.assertEqual((row["only the power cut fails"], row["instants"]), (1, 1))

    def test_unknown_is_never_passed(self):
        self.row("apt", 1, 0, "kill", "unknown", "silent")
        self.rows["apt", 1, 0, "kill"]["facts"] = None
        said = self.said()
        self.assertFalse(said["checks"]["every_machine_has_a_verdict"])
        self.assertEqual(said["instants"][0]["unknown"], 1)

    def test_a_step_that_was_never_reached_is_unknown(self):
        for fate in together.FATES[0]:
            self.row("apt", 1, 0, fate, "unknown", "no held in 240 s")
            del self.rows["apt", 1, 0, fate]["facts"]
        said = self.said()
        self.assertEqual((said["instants"][0]["unknown"], len(said["not_passed"])), (1, 3))

    def test_a_missing_machine_or_control_is_seen(self):
        del self.rows["apt", 1, 0, "power"], self.rows["unsafe", 0, 0, "restart"]
        self.assertEqual(self.broken(), ["every_step_has_every_fate", "clean_restart_passes"])

    def test_a_planted_fault_that_nobody_finds_is_seen(self):
        for how, name in (("config", "planted_settings_found"), ("page", "planted_page_found"), ("status", "planted_list_found")):
            with self.subTest(how):
                self.setUp()
                for age in together.AGES:
                    for fate in together.FATES[age]:
                        self.row(how, 1, age, fate)
                self.assertEqual(self.broken(), [name])

    def test_planted_settings_must_be_found_after_a_kill_and_after_a_power_cut(self):
        good = dict(self.rows)
        for fate in ("kill", "power"):
            self.rows = dict(good)
            self.row("config", 1, 8, fate)
            self.assertEqual(self.broken(), ["planted_settings_found"], fate)

    def test_parts_that_chose_other_steps_are_seen(self):
        (self.folder / "apt-2.steps").write_text('{"all": ["a"], "chosen": [["b", 1]]}')
        self.assertIn("every_part_chose_the_same_steps", self.broken())


class Twice(unittest.TestCase):
    def test_two_records_of_one_machine_are_never_joined(self):
        row = {"how": "apt", "number": 1, "age": 0, "fate": "kill", "state": "passed"}
        with self.assertRaisesRegex(SystemExit, "two records for apt 1 0 kill"):
            together.instants([row, {**row, "state": "failed"}])


if __name__ == "__main__":
    unittest.main()
