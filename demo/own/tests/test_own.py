"""Tests of the job queue, and of laptop.py with small programs that are wrong on
purpose. Run: python3 -m unittest discover -s demo/own/tests"""

import contextlib
import io
import json
import sys
import tempfile
import unittest
from fractions import Fraction
from pathlib import Path

OWN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(OWN))
import laptop  # noqa: E402

# The start of each small program: it speaks to laptop.py without the class Qpu.
ASKS = '''import json, sys
def ask(**request):
    print(json.dumps(request), flush=True)
    return json.loads(sys.stdin.readline())
def say(good):
    print(json.dumps({"cmd": "VERDICT", "result": "pass" if good else "fail", "note": ""}), flush=True)
'''


class Folder(unittest.TestCase):
    def setUp(self):
        kept = tempfile.TemporaryDirectory()
        self.addCleanup(kept.cleanup)
        self.folder = Path(kept.name)

    def program(self, text, **models):
        """Writes a program of this text and its models into the folder."""
        (self.folder / "program.sh").write_text('exec python3 -B "$OWN/mine.py" "$1"\n')
        (self.folder / "mine.py").write_text(ASKS + text)
        (self.folder / "models.json").write_text(json.dumps(models or {"a": ["1/10"]}))
        return laptop.Program(self.folder, "")

    def main(self, *words):
        """The exit code, and what was printed."""
        out, told = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(told):
            code = laptop.main([*map(str, words)])
        return code, out.getvalue(), told.getvalue()


class TheQueue(Folder):
    """By hand. A delivery gets no acknowledgement when the worker is killed, 1/100, or
    is not and its acknowledgement is lost, 99/100 * 1/50: 149/5000 together. Each
    delivery does the work, so a job is done twice just when its first one got none.
    Both of two jobs are right with the chance (4851/5000)^2 = 23532201/25000000."""

    BY_HAND = Fraction(1467799, 25000000)

    def futures(self, how):
        code, out, _ = self.main(OWN, how, "--out", self.folder / how)
        return code, json.loads(out), laptop.read(self.folder / how)

    def test_the_fault_fails_as_often_as_worked_out_by_hand(self):
        code, found, records = self.futures("before")
        self.assertEqual((code, Fraction(found["F"]), found["U"]), (1, self.BY_HAND, "0"))
        ended = {name: one["state"] for name, one in records.items() if one["state"] != "running"}
        # A job ends in 1 + 2 * 3 = 7 ways, and only one of them has no second delivery.
        self.assertEqual((len(ended), list(ended.values()).count("passed")), (49, 1))
        self.assertEqual(ended["root:none.none.none.none"], "passed")
        self.assertEqual(records["root:0.none.none.none.none"]["note"], "job 1 was done 2 times")

    def test_the_fix_never_fails_in_the_same_futures(self):
        code, found, records = self.futures("now")
        self.assertEqual((code, found["F"], found["P"], found["repeated"]), (0, "0", "1", 49))

    def test_one_future_is_repeated_by_its_name(self):
        code, out, _ = self.main(OWN, "before", "--future", "root:none.0.none.none.none.none")
        self.assertEqual((code, json.loads(out)), (1, {"state": "failed", "note": "job 1 was done 2 times"}))


class PlantedFaults(Folder):
    """Programs that break the rules of docs/OWN_PROGRAM.md, and what is said of them."""

    def test_a_program_that_asks_something_else_the_second_time_is_refused(self):
        program = self.program('''from pathlib import Path
at = Path(__file__).with_name("count"); n = at.exists(); at.touch()
ask(cmd="DRAW", model="b" if n else "a"); say(True)''', a=["1/10"], b=["1/10"])
        with self.assertRaisesRegex(laptop.Refused, "asked for b, and for a before"):
            laptop.explore(program, 10)

    def test_a_program_that_asks_less_than_the_name_of_a_future_is_refused(self):
        program = self.program('ask(cmd="DRAW", model="a"); say(True)')
        with self.assertRaisesRegex(laptop.Refused, "asked 1 questions, and the future has 2"):
            laptop.one(program, "root:none.none")

    def test_no_verdict_is_unknown_and_never_passed(self):
        self.program('if ask(cmd="DRAW", model="a")["errors"]: sys.exit()\nsay(True)')
        code, out, told = self.main(self.folder, "")
        self.assertEqual((code, json.loads(out)["U"]), (1, "1/10"))
        self.assertIn("1 gave no verdict", told)

    def test_a_program_that_hangs_is_unknown(self):
        program = self.program('import time; time.sleep(60)')
        self.assertIsNone(laptop.play(program, lambda model: [], seconds=0.5).state)

    def test_a_verdict_that_is_not_the_same_again_is_found_by_the_checker(self):
        self.program('''from pathlib import Path
at = Path(__file__).with_name("count"); n = at.exists(); at.touch()
say(not n)''')
        code, _, told = self.main(self.folder, "")
        self.assertEqual(code, 2)
        self.assertIn("the ledger says passed, the repeated run failed", told)

    def test_a_limit_leaves_the_rest_unknown(self):
        self.program('ask(cmd="DRAW", model="a"); say(True)')
        code, out, _ = self.main(self.folder, "", "--futures", 1)
        self.assertEqual((code, json.loads(out)["P"], json.loads(out)["U"]), (1, "9/10", "1/10"))

    def test_what_it_cannot_play_is_refused(self):
        for text, why in (('ask(cmd="DRAW", model="c")', "no model c"), ('ask(cmd="MEASURE", qubit=0)', "only DRAW"),
                          ('print("hello", flush=True); sys.stdin.read()', "not a request")):
            self.program(text)
            code, _, told = self.main(self.folder, "")
            self.assertEqual(code, 2)
            self.assertIn(why, told)

    def test_several_errors_in_one_model_are_all_tried(self):
        self.program('say(len(ask(cmd="DRAW", model="a")["errors"]) < 2)', a=["1/10", "1/5"])
        code, out, _ = self.main(self.folder, "")
        self.assertEqual((code, json.loads(out)["F"], json.loads(out)["repeated"]), (1, "1/50", 4))


class BothWays(Folder):
    """What the workflow compares: the records of the laptop, and those of the machines."""

    def setUp(self):
        super().setUp()
        self.program('say(not ask(cmd="DRAW", model="a")["errors"])')
        self.here = self.folder / "here"
        self.main(self.folder, "", "--out", self.here)

    def different(self, change):
        records = [json.loads(line) for line in self.here.read_text().splitlines()]
        there = self.folder / "there"
        there.write_text("".join(json.dumps(one) + "\n" for one in change(records)))
        return self.main("--same", self.here, there)

    def test_the_same(self):
        code, out, _ = self.different(lambda records: reversed(records))
        self.assertEqual((code, json.loads(out)), (0, {"same": True, "futures": 2, "different": []}))

    def test_a_planted_difference_is_found(self):
        def changed(**what):
            return lambda records: [one | what if one["world"] == "root:0" else one for one in records]
        for change in (changed(state="passed"), changed(state="running"), changed(p="1/9"), changed(note="other"),
                       lambda records: [one for one in records if one["world"] != "root:0"]):
            code, out, _ = self.different(change)
            self.assertEqual((code, [one["future"] for one in json.loads(out)["different"]]), (1, ["root:0"]))

    def test_nothing_is_not_the_same(self):
        self.here.write_text("")
        self.assertEqual(self.different(lambda records: [])[0], 1)

    def test_no_verdict_in_both_is_not_the_same(self):
        text = self.here.read_text().replace('"failed"', '"running"')
        self.here.write_text(text)
        self.assertEqual(self.different(lambda records: records)[0], 1)


if __name__ == "__main__":
    unittest.main()
