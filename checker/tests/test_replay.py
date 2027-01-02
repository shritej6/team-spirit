"""Runs the command line on a real program (teleport.py), with right and with wrong ledgers."""
import contextlib
import io
import json
import sys
import tempfile
import unittest
import unittest.mock
from fractions import Fraction
from pathlib import Path

from checker.__main__ import main
from checker.tests.test_ledger import row

PROGRAM = [sys.executable, str(Path(__file__).with_name("teleport.py"))]
MODELS = {"three": ["1/10", "1/20", "1/2"], "shots": {"one_of": ["1/2", "1/3", "1/6"]}}


def teleport_rows(forget_z=False):
    """Written by hand: four equal worlds. The last measurement is certain, so it has no record."""
    rows = [row("root:0", state="running"), row("root:1", state="running")]
    return rows + [row(f"root:{z}.{x}", state="failed" if forget_z and z == "1" else "passed")
                   for z, x in ("00", "01", "10", "11")]


def draw_rows():
    return [row("root:none", "171/400"), row("root:0", "19/400"),
            row("root:1", "9/400", "failed"), row("root:1,2", "9/400", "failed")]


class Checked(unittest.TestCase):
    """Helpers that the other test files use too."""

    def check(self, rows, *flags, options=()):
        """Returns the exit code, the report and the problems."""
        with tempfile.TemporaryDirectory() as folder:
            export, models = Path(folder, "export"), Path(folder, "models")
            export.write_text("".join(json.dumps(r) + "\n" for r in rows))
            models.write_text(json.dumps(MODELS))
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = main([*options, "--models", str(models), str(export), "--", *PROGRAM, *flags])
        return code, json.loads(out.getvalue() or "{}"), err.getvalue()

    def problem(self, why, rows, *flags, options=(), code=1):
        """Expects that the checker refuses these rows because of `why`."""
        found, report, problems = self.check(rows, *flags, options=options)
        self.assertEqual((found, report), (code, {}))  # no failure rate from a bad ledger
        self.assertIn(why, problems)


class Replay(Checked):
    def test_correct_teleportation(self):
        code, report, _ = self.check(teleport_rows())
        self.assertEqual((code, report["repeated"], report["F"], report["P"]), (0, 4, "0", "1"))

    def test_failures_repeat(self):
        code, report, _ = self.check(teleport_rows(True), "--forget-z")
        self.assertEqual((code, report["failure_rate_between"]), (0, ["1/2", "1/2"]))

    def test_draw(self):
        code, report, _ = self.check(draw_rows(), "--draw")
        self.assertEqual((code, report["F"], report["P"], report["U"]), (0, "9/200", "19/40", "12/25"))

    def test_probabilities_swapped_with_the_same_sum(self):
        rows = teleport_rows()
        rows[0]["p"], rows[1]["p"] = "1/4", "3/4"
        self.problem("should be 0.5", rows)

    def test_probability_too_small(self):
        rows = teleport_rows()
        rows[0]["p"] = "1/4"  # the ledger alone would only call the rest unknown
        self.problem("should be 0.5", rows)
        rows = draw_rows()
        rows[2]["p"] = "8/400"
        self.problem("should be 0.0225", rows, "--draw")

    def test_rounding_is_allowed_but_not_more(self):
        rows = teleport_rows()
        rows[0]["p"] = "4999999999999/10000000000000"
        self.assertEqual(self.check(rows)[0], 0)
        self.problem("should be 0.5", rows, options=["--tolerance", "0"])

    def test_without_an_option_a_chance_that_is_off_by_a_little_is_found(self):
        for off in (Fraction(1, 200), Fraction(1, 10**8)):  # far less than a wrong gate makes
            with self.subTest(off):
                rows = teleport_rows()
                rows[0]["p"] = str(Fraction(1, 2) - off)
                self.problem("should be 0.5", rows)

    def test_verdict_changed_either_way(self):
        rows = teleport_rows(True)
        rows[-1]["state"] = "passed"
        self.problem("the ledger says passed, the repeated run failed", rows, "--forget-z")
        rows = teleport_rows()
        rows[-1]["state"] = "failed"
        self.problem("the ledger says failed, the repeated run passed", rows)

    def test_only_failed_skips_passed_worlds(self):
        code, report, _ = self.check(teleport_rows(True), "--forget-z", options=["--only-failed"])
        self.assertEqual((code, report["repeated"]), (0, 2))

    def test_a_certain_measurement_has_no_record(self):
        rows = teleport_rows()
        rows[-1]["state"] = "running"
        for answer, state in (("0", "passed"), ("1", "failed")):
            self.problem("a verdict after 2 of 3 answers",
                         [*rows, row(f"root:1.1.{answer}", "1", state)])

    def test_wrong_number_of_answers(self):
        self.problem("asks for more than the 1 recorded", [row("root:0"), row("root:1")])
        self.problem("asks for more than", teleport_rows(), "--fault=extra")
        self.problem("a verdict after 0 of 2 answers", teleport_rows(), "--fault=early")

    def test_answers_of_the_wrong_kind(self):
        self.problem("cannot give '2'", [row("root:2")])
        for bad in ("3", "2,1", "1,1", "01", "x", "1,"):
            with self.subTest(answer=bad):
                self.problem("list of errors", [row(f"root:{bad}")], "--draw")

    def test_software_that_misbehaves(self):
        self.problem("not JSON", teleport_rows(), "--fault=garbage", code=2)
        self.problem("stopped without a verdict", teleport_rows(), "--fault=silent", code=2)
        self.problem("no verdict within 1 seconds", teleport_rows()[:3], "--fault=hang",
                     options=["--timeout", "1"], code=2)

    def test_flaky_software(self):
        self.problem("30 repeated runs do", teleport_rows(), "--fault=flaky", options=["--repeat", "30"])

    def test_claim(self):
        good, bad = ["--claim", "1/2", "1/2", "0"], ["--claim", "1/4", "1/2", "1/4"]
        self.assertEqual(self.check(teleport_rows(True), "--forget-z", options=good)[0], 0)
        self.problem("the engine reports F = 1/4", teleport_rows(True), "--forget-z", options=bad)

    def test_cannot_check(self):
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(main(["/does/not/exist"]), 2)
            with tempfile.NamedTemporaryFile("w") as file:
                file.write(json.dumps(row("root:0")))
                file.flush()
                self.assertEqual(main([file.name, "--", "/does/not/exist"]), 2)


class Reasons(Checked):
    """What --json says, for a program that reads it."""

    def reasons(self, rows, *flags, options=()):
        """Exit code, the answer, and the kinds of its problems."""
        code, answer, _ = self.check(rows, *flags, options=["--json", *options])
        self.assertFalse(answer["ok"])
        self.assertNotIn("F", answer)  # never a failure rate beside a problem
        return code, answer, [problem["kind"] for problem in answer["problems"]]

    def test_only_the_changed_world_differs(self):
        rows = teleport_rows(True)
        rows[-1]["state"] = "passed"
        code, answer, kinds = self.reasons(rows, "--forget-z")
        self.assertEqual((code, answer["differs"], kinds, answer["repeated"]), (1, ["root:1.1"], ["differs"], 3))
        self.assertEqual(answer["problems"][0]["world"], "root:1.1")

    def test_what_gives_no_verdict_does_not_differ(self):
        for fault, kind in (("silent", "stopped"), ("garbage", "output"), ("hang", "time")):
            with self.subTest(fault):
                code, answer, kinds = self.reasons(teleport_rows()[:3], f"--fault={fault}", options=["--timeout", "1"])
                self.assertEqual((code, answer["differs"], answer["repeated"]), (2, [], 0))
                self.assertEqual(set(kinds), {kind})

    def test_other_chances_and_a_model_that_was_not_given(self):
        rows = draw_rows()
        rows[0]["p"] = "1/3"
        code, answer, kinds = self.reasons(rows, "--draw")
        self.assertEqual((code, answer["differs"], kinds), (1, [], ["asks"]))
        with unittest.mock.patch.dict(MODELS, clear=True):
            code, answer, kinds = self.reasons(draw_rows(), "--draw")
        self.assertEqual((code, answer["differs"], set(kinds)), (2, [], {"model"}))

    def test_what_disagrees_counts_more_than_what_was_not_checked(self):
        code, _, kinds = self.reasons(teleport_rows(), "--fault=silent", options=["--claim", "1", "0", "0"])
        self.assertEqual((code, kinds[0], kinds[-1]), (1, "totals", "stopped"))

    def test_problems_of_the_whole_export(self):
        twice = [*teleport_rows(), teleport_rows()[0]]
        code, answer, kinds = self.reasons(twice)
        self.assertEqual((code, kinds, answer["problems"][0]["world"]), (1, ["records"], None))
        with contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(main(["--json", "/does/not/exist"]), 2)
        self.assertEqual(json.loads(out.getvalue())["problems"][0]["kind"], "input")

    def test_json_changes_nothing_when_all_agrees(self):
        self.assertEqual(self.check(teleport_rows(), options=["--json"]), self.check(teleport_rows()))
