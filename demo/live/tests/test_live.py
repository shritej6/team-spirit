"""The rules for the live machine, and what summary.py makes of the reports. Each rule
gets a planted fault, and must name it.
Run: python3 -m unittest discover -s demo/live/tests"""
import contextlib
import copy
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import rules  # noqa: E402
import summary  # noqa: E402

LOOK = {"kernel": "dd", "processes": [{"process": 7, "started": "9", "draining": False, "files": "aa"}], "disk": "bb",
        "old_files": [], "shield_files": [], "key_exchange": "X25519"}
COUNTED = {"steps": ["open x", "write x"], "code": 0, "reply": [], "wrong": []}
CHECKER = {"ok": True, "U": "0"}


def record(number, state="passed", words="nobody cut off", **facts):
    """One future as rules.read gives it."""
    return {"state": state, "words": words,
            "facts": {"future": number, "closed": True, "look": LOOK, **facts}}


class MayItBeApplied(unittest.TestCase):
    """Three good futures. Each test breaks one thing in them."""

    def setUp(self):
        self.found = {number: record(number) for number in range(3)}

    def why_not(self, counted=COUNTED, checker=CHECKER):
        return rules.kill_test(self.found, counted, checker, LOOK)["why_not"]

    def test_all_well(self):
        self.assertEqual(self.why_not(), [])

    def test_one_failed_copy(self):
        self.found[2] = record(2, "failed", "killed before step 2, write x: 4 of 20 old connections cut off")
        self.assertIn("step 2, write x", self.why_not()[0])
        self.assertEqual(rules.kill_test(self.found, COUNTED, CHECKER, LOOK)["reasons"], {"customers cut off": 1})

    def test_unknown_is_never_passed(self):
        self.found[1] = {"state": "unknown", "words": "", "facts": None}
        self.assertIn("not every future has a verdict", self.why_not()[0])
        del self.found[1]
        self.assertIn("not every future has a verdict", self.why_not()[0])

    def test_an_upgrade_that_does_not_finish(self):
        self.assertIn("does not finish on a copy: libc", self.why_not({**COUNTED, "code": 1, "reply": ["libc"]})[0])

    def test_a_copy_that_reaches_the_machine_outside(self):
        self.found[0] = record(0, closed=False)
        self.assertEqual(self.why_not(), ["a copy could reach the machine outside"])

    def test_a_copy_of_another_server(self):
        self.found[0] = record(0, look={**LOOK, "disk": "cc"})
        self.assertEqual(self.why_not(), ["a copy is not as the live machine was"])

    def test_the_checker_does_not_agree(self):
        for said in ({}, {"ok": False, "U": "0"}, {"ok": True, "U": "1/3"}):
            self.assertEqual(self.why_not(checker=said), ["the independent checker does not agree"])


class TheLiveMachine(unittest.TestCase):
    def test_a_change_since_the_save_is_named(self):
        self.assertEqual(rules.unchanged(LOOK, copy.deepcopy(LOOK)), [])
        for name in rules.STATIC:
            self.assertIn(name, rules.unchanged(LOOK, {**LOOK, name: "other"})[0])

    def test_every_lost_answer_is_named(self):
        served = {"old": {"good": 9}, "new": {"good": 2}}
        outside = {"seen": {"saved": {"answers": {"good": 5}}}}
        self.assertEqual(rules.customers(served, outside), [])
        outside["seen"]["saved"]["answers"]["cut off"] = 1
        self.assertEqual(rules.customers(served, outside), ["customers outside, saved: 1 times cut off"])
        self.assertEqual(rules.customers({"old": {}, "new": {"good": 1}}, {"seen": {}}),
                         ["old connections: no answer was seen"])
        self.assertIn("a download was wrong", rules.customers({**served, "downloads_wrong": ["a download was wrong"]},
                                                              {"seen": {}}))

    def test_why_a_future_failed(self):
        for words, why in (("x: 4 of 20 old connections cut off", "customers cut off"),
                           ("x: the upgrade cannot be run again: {}", "upgrade refused"),
                           ("x: nginx's main process is dead", "main process dead"), ("x: odd", "other")):
            self.assertEqual(rules.kind(words), why)


class Records(unittest.TestCase):
    def test_the_first_machine_is_no_future(self):
        lines = [json.dumps({"parent": None, "answer": None, "state": "running", "note": None}),
                 json.dumps({"parent": "root", "answer": "1", "state": "passed", "note": 'well\n{"a": 1}'})]
        self.assertEqual(rules.read(lines), {1: {"state": "passed", "words": "well", "facts": {"a": 1}}})


class Summary(unittest.TestCase):
    def setUp(self):
        self.report = {"state": "just-started", "how": "now", "planted": None,
                       "live": {"why_not": [], "applied": {"state": "new"}, "upgraded": True, "untouched": False,
                                "customers_wrong": [], "test": {"failed": []}}}

    def wrong(self, **live):
        """The problems of a good report in which these values of the live machine are changed."""
        return summary.problems({**self.report, "live": {**self.report["live"], **live}})

    def test_all_well(self):
        self.assertEqual(self.wrong(), [])
        self.assertEqual(self.wrong(why_not=["x"], applied=None, upgraded=False, untouched=True), [])

    def test_each_fault(self):
        self.assertIn("although a rule said no", self.wrong(why_not=["x"], untouched=True)[0])
        self.assertIn("without a yes", self.wrong(why_not=["x"], applied=None)[0])
        self.assertIn("but it is not", self.wrong(upgraded=False)[0])
        self.assertIn("cut off", self.wrong(customers_wrong=["cut off"])[0])
        self.report["how"] = "cut"
        self.assertEqual(self.wrong(), ["the planted bad upgrade was not found"])
        self.report.update(how="now", planted="reload")
        self.assertIn("the planted change of the live machine was not seen", summary.problems(self.report))
        self.report["live"]["why_not"] = ["the live machine is not as it was when it was copied: processes"]
        self.assertNotIn("the planted change of the live machine was not seen", summary.problems(self.report))
        self.report["live"]["why_not"] = []
        self.report.update(how="now", planted="worker")
        self.assertEqual(len(self.wrong()), 2)
        self.report.update(planted=None, fresh={"look": LOOK})
        self.assertEqual(self.wrong(look=LOOK), ["the fresh start was a copy of the live machine"])
        self.assertEqual(self.wrong(look={**LOOK, "kernel": "ee"}), [])
        self.assertEqual(summary.problems({"error": "no machine"}), ["no machine"])

    def written(self, *reports):
        """A folder that holds these reports."""
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        for number, report in enumerate(reports):
            (Path(folder.name) / f"{number}.json").write_text(json.dumps({"format": "live 1", **report}))
        return Path(folder.name)

    def said(self, do, *words):
        """Runs a command of summary.py. Returns its result, and what it printed."""
        with contextlib.redirect_stdout(io.StringIO()) as said:
            return do(*map(str, words)), said.getvalue()

    def test_the_check_ends_with_an_error_when_one_report_is_wrong(self):
        ended, said = self.said(summary.check, self.written(self.report))
        self.assertEqual((ended, said.startswith("PASS")), (False, True))
        ended, said = self.said(summary.check, self.written(self.report, {**self.report, "error": "no machine"}))
        self.assertEqual((ended, said), (True, "1: no machine\n"))

    def test_joined_reports_have_their_order_and_each_future_its_way(self):
        long = {**self.report, "state": "long-use"}
        folder = self.written(long, {**self.report, "how": "cut"}, self.report)
        (folder / "just-started-live.worlds").write_text('{"a": 1}\n{"a": 2}\n')
        (folder / "just-started-fresh.worlds").write_text('{"a": 3}\n')
        self.assertTrue(self.said(summary.join, folder, folder / "all")[0])   # nobody noticed the bad one
        joined = json.loads((folder / "all.json").read_text())
        self.assertEqual([(one["state"], one["how"]) for one in joined],
                         [("just-started", "now"), ("just-started", "cut"), ("long-use", "now")])
        lines = [json.loads(line) for line in (folder / "all.jsonl").read_text().splitlines()]
        self.assertEqual([(one["how"], one["way"], one["record"]["a"]) for one in lines],
                         [(how, way, a) for how in ("now", "cut") for way, a in (("live", 1), ("live", 2), ("fresh", 3))])

    def test_the_table_says_what_became_of_each_server(self):
        seen = {name: {"longest_ms": ms} for name, ms in (("before", 1.5), ("saved", 20), ("copies run", 3))}
        good = {"passed": 2, "futures": 3, "reasons": {"customers cut off": 1}}
        rows = []
        for upgraded, untouched, same, words in ((True, False, True, "| yes | upgraded |"), (False, True, False, "| **no** | untouched |"),
                                                 (True, True, None, "|  | was upgraded already |")):
            live = {**self.report["live"], "upgraded": upgraded, "untouched": untouched, "test": good, "outside": {"seen": seen}}
            rows.append(({**self.report, "live": live, "fresh": {"starts": False}, "same": same}, words))
        folder = self.written()
        (folder / "all.json").write_text(json.dumps([*(row for row, _ in rows), {"state": "x", "error": "no machine"}]))
        ended, said = self.said(summary.table, folder / "all.json")
        lines = said.splitlines()[2:]
        self.assertFalse(ended)
        for line, (_, words) in zip(lines, rows):
            self.assertIn(words, line)
            self.assertIn("| 2 of 3 passed (1 customers cut off) | nginx does not start |", line)
            self.assertIn("| 1.5, 20, 3 ms |", line)
        self.assertEqual(lines[3], "| x | no machine | | | | |")


class Joined(unittest.TestCase):
    def test_a_joined_file_is_not_read_again(self):
        with tempfile.TemporaryDirectory() as folder:
            report = {"format": "live 1", "state": "just-started", "how": "now", "planted": None, "error": "x"}
            (Path(folder) / "just-started.json").write_text(json.dumps(report))
            for _ in range(2):
                summary.join(folder, f"{folder}/all")
                self.assertEqual([one for _, one in summary.read([folder])], [report])


if __name__ == "__main__":
    unittest.main()
