"""python3 -m unittest discover -s demo/live/tests

Each rule gets a planted fault, and must name it."""
import copy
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
    return {"state": state, "words": words,
            "facts": {"future": number, "closed": True, "look": LOOK, **facts}}


class MayItBeApplied(unittest.TestCase):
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
        self.report.update(how="now", planted="worker")
        self.assertEqual(len(self.wrong()), 2)
        self.report.update(planted=None, fresh={"look": LOOK})
        self.assertEqual(self.wrong(look=LOOK), ["the fresh start was a copy of the live machine"])
        self.assertEqual(self.wrong(look={**LOOK, "kernel": "ee"}), [])
        self.assertEqual(summary.problems({"error": "no machine"}), ["no machine"])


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
