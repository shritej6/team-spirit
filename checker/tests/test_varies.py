"""Software whose verdict changes from run to run, and worlds that are repeated at the same time."""
import sys
import tempfile
from pathlib import Path
from unittest import mock

from checker.tests import test_replay
from checker.tests.test_ledger import row

# usage: PROGRAM FILE ENDINGS: its run number n gives the verdict of letter n of ENDINGS. "-" gives none.
MOODY = """
import json, sys
outcome = (print(json.dumps({"cmd": "DRAW", "model": "shots"}), flush=True), json.loads(input()))[1]["outcome"]
with open(f"{sys.argv[1]}-{outcome}", "a+") as file:
    file.write("x"); file.seek(0)
    ending = sys.argv[2][len(file.read()) - 1]
if ending != "-":
    print(json.dumps({"cmd": "VERDICT", "result": {"p": "pass", "f": "fail"}[ending], "note": ""}), flush=True)
"""
# usage: PROGRAM FOLDER: passes only when three of it run at the same time.
TOGETHER = """
import json, pathlib, sys, time
outcome = (print(json.dumps({"cmd": "DRAW", "model": "shots"}), flush=True), json.loads(input()))[1]["outcome"]
pathlib.Path(sys.argv[1], str(outcome)).touch()
until = time.monotonic() + 3
while len(list(pathlib.Path(sys.argv[1]).iterdir())) < 3 and time.monotonic() < until: time.sleep(0.01)
passed = len(list(pathlib.Path(sys.argv[1]).iterdir())) == 3
print(json.dumps({"cmd": "VERDICT", "result": "pass" if passed else "fail", "note": ""}), flush=True)
"""


class Varies(test_replay.Checked):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def repeat(self, program, rows, *words, options=()):
        with mock.patch.object(test_replay, "PROGRAM", [sys.executable, "-c", program]):
            return self.check(rows, *words, options=["--json", *options])[:2]

    def moody(self, recorded, endings):
        """Repeats one world whose runs end as the letters of `endings` say."""
        file = self.folder / f"{recorded}{endings}"
        return self.repeat(MOODY, [row("root:0", "1/2", recorded)], str(file), endings,
                           options=["--repeat", str(len(endings))])

    def test_now_one_verdict_and_now_the_other(self):
        for recorded, endings in (("passed", "pf"), ("passed", "fp"), ("failed", "ffp"), ("failed", "ppf")):
            with self.subTest(recorded=recorded, endings=endings):
                code, answer = self.moody(recorded, endings)
                self.assertEqual((code, answer["varies"], answer["differs"], answer["repeated"]), (1, ["root:0"], [], 0))

    def test_always_the_other_verdict_differs(self):
        code, answer = self.moody("passed", "fff")
        self.assertEqual((code, answer["varies"], answer["differs"]), (1, [], ["root:0"]))

    def test_always_the_same_verdict_agrees(self):
        code, answer = self.moody("failed", "fff")
        self.assertEqual((code, answer["repeated"]), (0, 1))

    def test_a_run_without_a_verdict_was_not_checked(self):
        for endings in ("-p", "p-", "f-"):
            with self.subTest(endings):
                code, answer = self.moody("passed", endings)
                self.assertEqual((code, answer["varies"], answer["differs"]), (2, [], []))

    def test_several_worlds_at_one_time(self):
        rows = [row(f"root:{n}", p) for n, p in enumerate(("1/2", "1/3", "1/6"))]
        code, answer = self.repeat(TOGETHER, rows, str(self.folder), options=["--parallel", "3", "--repeat", "1"])
        self.assertEqual((code, answer["repeated"]), (0, 3))

    def test_one_after_the_other_unless_asked(self):
        rows = [row(f"root:{n}", p) for n, p in enumerate(("1/2", "1/3", "1/6"))]
        code, answer = self.repeat(TOGETHER, rows, str(self.folder), options=["--repeat", "1"])
        self.assertEqual((code, answer["differs"]), (1, ["root:0", "root:1"]))
