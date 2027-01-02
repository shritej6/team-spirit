"""The smallest set of events that still fails, app.reduce. A test named "planted" puts a fault in, and
the program must notice it: python3 -m unittest discover -t . -s app/tests"""

from __future__ import annotations

import io
import json
import shutil
import sqlite3
import tempfile
import unittest
from contextlib import closing, redirect_stderr, redirect_stdout
from pathlib import Path

from app import reduce
from app.cluster import ROOT
from app.lineage import RECORDED, trace
from demo.own.laptop import Ending

ONE = "root:none.0.none.none.none.none.none.none.none.none.none"  # pay: killed in order 1, try 1


def recorded(program: str) -> Path:
    [run] = RECORDED.glob(f"{program}-[0-9]*")
    return run


def with_events(run: Path, count: int) -> str:
    """A failed future of a run in which this many things went wrong."""
    return next(entry["id"] for entry in trace(run)["entries"] if entry.get("verdict") == "failed"
                and sum(answer != "none" for answer in entry["id"].partition(":")[2].split(".")) == count)


def shop(rule, endings=None):
    """Plays the payment without the real shop. `rule` says from the events that happened whether it
    fails. `endings`, when given, are used first, one for each run."""
    def play(mission, answer):
        happened = []
        for order in range(1, 4):
            for number in range(1, 4):
                fault = next((what for what in mission.questions if answer(what)), None)
                if fault is None:
                    break
                happened.append((order, number, fault))
        return endings.pop(0) if endings else Ending("failed" if rule(happened) else "passed", "")
    return play


def twice(happened) -> bool:
    """Whether the shop before the fix fails: an order is paid twice, or the customer hears "failed"
    after the money was taken."""
    for order in range(1, 4):
        faults = [what for at, _, what in happened if at == order]
        taken = sum(what != "request_lost" for what in faults) + (len(faults) < 3)
        if taken > 1 or taken and len(faults) == 3:
            return True
    return False


class Recorded(unittest.TestCase):
    """The real shop, run again for recorded futures."""

    def test_one_event_of_three_is_enough_before_the_fix(self):
        run = recorded("pay-before")
        found = reduce.reduce(run, with_events(run, 3))
        self.assertEqual((len(found["events"]), {len(one) for one in found["smallest"]}), (3, {1}))
        self.assertTrue(found["complete"] and found["all_the_same"], found["why"])
        self.assertTrue(all(len(one["results"]) == 2 for one in found["tries"]))
        self.assertEqual(found["tries"][1]["result"], "passed", "with no event nothing is wrong")

    def test_all_three_lost_answers_are_needed_after_the_usual_fix(self):
        run = recorded("pay-usual")
        found = reduce.reduce(run, with_events(run, 3))
        self.assertEqual(found["smallest"], [found["events"]])
        self.assertTrue(found["complete"])
        self.assertEqual(len(found["tries"]), 8)  # the future itself, none, 3 of one, 3 of two
        self.assertEqual(found["machines"]["different"], [])
        self.assertGreater(found["machines"]["compared"], 1)


    def test_the_job_queue_needs_one_event_and_its_machines_say_the_same(self):
        found = reduce.reduce(ROOT / "demo/own/recorded/before", "root:none.0.none.0.0.none.0")
        self.assertEqual((len(found["events"]), found["smallest"]), (4, [[(1, 1, "ack_lost")], [(2, 1, "killed")]]))
        self.assertTrue(found["machines"]["holds_all"])
        self.assertEqual(reduce.exit_code(found), 0)
        self.assertIn("any one of these alone", reduce.text(found))


class Copied(unittest.TestCase):
    """A recorded run that can be changed, and a shop that is played by a rule."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.run_folder = Path(shutil.copytree(recorded("pay-before"), Path(folder.name) / "run"))
        self.future = with_events(self.run_folder, 2)
        self.change("UPDATE worlds SET note = ''")

    def change(self, what: str, *values: object) -> None:
        with closing(sqlite3.connect(self.run_folder / "run.db")) as db, db:
            self.assertTrue(db.execute(what, values).rowcount)

    def about(self, **what: object) -> None:
        path = self.run_folder / "about.json"
        path.write_text(json.dumps(json.loads(path.read_text()) | what))

    def reduce(self, rule=bool, endings=None, **more):
        return reduce.reduce(self.run_folder, self.future, play=shop(rule, endings), **more)

    def test_it_is_complete_when_all_smaller_ones_were_tried(self):
        found = self.reduce(lambda happened: len(happened) > 1)
        self.assertEqual((found["complete"], found["smallest"]), (True, [found["events"]]))

    def test_planted_a_verdict_that_is_not_the_same_again(self):
        good, bad = Ending("passed", ""), Ending("failed", "")
        found = self.reduce(lambda happened: len(happened) > 1, [bad, bad, good, bad])
        self.assertEqual((found["tries"][1]["result"], found["all_the_same"], found["complete"]), ("not the same", False, False))

    def test_planted_no_verdict_is_unknown_and_not_passed(self):
        bad, nothing = Ending("failed", ""), Ending(None, "")
        found = self.reduce(lambda happened: len(happened) > 1, [bad, bad, nothing, nothing])
        self.assertEqual((found["tries"][1]["result"], found["complete"]), ("unknown", False))

    def test_planted_a_limit_is_not_complete(self):
        found = self.reduce(lambda happened: len(happened) > 1, most=2)
        self.assertEqual((found["complete"], len(found["tries"])), (False, 2))
        self.assertIn("limit", found["why"])

    def test_planted_a_machine_that_said_something_else_is_found(self):
        found = self.reduce(twice)
        self.assertTrue(found["machines"]["holds_all"])
        self.assertEqual((found["machines"]["different"], reduce.exit_code(found)), ([], 0))
        # The sums of the run stay right: only this verdict is another one.
        nothing = ".".join(["root:none", *["none"] * 8])
        self.change("UPDATE worlds SET state = 'failed' WHERE name = ?", nothing)
        found = self.reduce(twice)
        self.assertEqual(({one["future"] for one in found["machines"]["different"]}, reduce.exit_code(found)), ({nothing}, 1))
        self.assertIn("2 of them said something else", reduce.text(found))

    def test_planted_a_future_that_passes_here_is_refused(self):
        with self.assertRaisesRegex(reduce.NotReduced, "did not fail again"):
            self.reduce(lambda happened: False)

    def test_planted_a_program_that_asks_other_questions_is_refused(self):
        def play(mission, answer):
            answer("killed")
        with self.assertRaisesRegex(reduce.NotReduced, "asked for killed"):
            reduce.reduce(self.run_folder, self.future, play=play)

    def test_planted_a_run_whose_chances_do_not_add_up_is_refused(self):
        self.change("UPDATE worlds SET weight = '1/2' WHERE name = ?", self.future)
        with self.assertRaisesRegex(reduce.NotReduced, "do not add up"):
            self.reduce()

    def test_planted_a_run_that_did_not_end_well_is_refused(self):
        self.about(failed_to_run=True)
        with self.assertRaisesRegex(reduce.NotReduced, "did not end well"):
            self.reduce()

    def test_an_event_that_cannot_happen_alone_is_said(self):
        found = reduce.attempt(reduce.MISSIONS["pay-usual"], [(1, 2, "killed")], shop(bool))
        self.assertEqual(found["not_reached"], [(1, 2, "killed")])

    def test_after_the_last_try_the_next_order_begins(self):
        events = [(1, number, "request_lost") for number in (1, 2, 3)] + [(3, 1, "killed")]
        self.assertEqual(reduce.attempt(reduce.MISSIONS["pay-usual"], events, shop(bool))["not_reached"], [])

    def test_only_our_own_missions(self):
        for program in ("upgrade-before", "chip", "nvidia", "vote", "something else"):
            self.about(program=program)
            with self.assertRaisesRegex(reduce.NotReduced, "only the payment and demo/own"):
                self.reduce()

    def test_only_a_failed_future(self):
        for future in ("root:none.none", "root:9", ".".join(["root:none", *["none"] * 8])):
            with self.assertRaisesRegex(reduce.NotReduced, "no failed future"):
                reduce.reduce(self.run_folder, future)


class Command(unittest.TestCase):
    """The command: its exit codes and its two kinds of output."""
    def run_it(self, *words: str) -> tuple[int, str, str]:
        out, told = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(told):
            code = reduce.main([*words])
        return code, out.getvalue(), told.getvalue()

    def test_json_and_plain_text(self):
        code, out, _ = self.run_it(str(recorded("pay-before")), ONE)
        self.assertEqual((code, len(json.loads(out)["smallest"])), (0, 1))
        code, out, _ = self.run_it(recorded("pay-before").name, ONE, "--text")
        self.assertEqual(code, 0)
        self.assertIn("No smaller set of its events fails: all were tried.", out)
        self.assertIn("Order 1, try 1", out)

    def test_what_cannot_be_reduced_says_why(self):
        code, _, told = self.run_it(recorded("vote").name, "root:0,1")
        self.assertEqual(code, 2)
        self.assertIn("only the payment", told)


if __name__ == "__main__":
    unittest.main()
