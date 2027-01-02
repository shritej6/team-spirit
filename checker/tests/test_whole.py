"""The judge of `vx change` finds each broken rule, by that rule alone, and never guesses.

`Records` is one small trial that keeps every rule. Each test spoils one thing in it.
"""
import contextlib
import gzip
import io
import json
import tempfile
import unittest
from pathlib import Path

from checker import whole

BEGAN, DONE = 1000, 2000


def line(c, t0, t1, version, seq, n=None, **other):
    """One answer. Member b counts from 500, so that the two counts are never mixed up."""
    return {"c": c, "n": n, "op": "add", "t0": t0, "t1": t1, "ok": True, "va": version, "vb": version,
            "life": "9f", "seq": seq, "life_b": "3c", "seq_b": seq + 500, "err": None, **other}


def failed(c, n, t0, t1):
    return {"c": c, "n": n, "op": "add", "t0": t0, "t1": t1, "ok": False, "err": "no answer"}


class Records:
    """A change that is committed while connections 1 and 2 stay in use. 3 is new."""

    def __init__(self):
        self.trial = {"format": "whole 1", "trial": "r1-001", "promise": "memory", "kind": "worker", "step_at_hit": "saved",
                      "hit_ns": 1500, "began_ns": BEGAN, "said_done_ns": DONE, "caller_exit": None,
                      "state": "committed", "members": ["a", "b", "c"], "left_over": []}
        self.plan = {"trial": "r1-001", "promise": "memory", "at_ns": 50}
        self.lines = [
            line(1, 100, 110, 1, 1, 11), line(2, 105, 120, 1, 2, 21),
            line(1, 200, 210, 1, 3, 12), line(2, 205, 220, 1, 4, 22),
            line(1, 990, 1800, 2, 5, 13), line(2, 1100, 1810, 2, 6, 23),
            line(3, 1900, 1910, 2, 7, 31),
            line(1, 2100, 2110, 2, 8, 14), line(2, 2120, 2130, 2, 9, 24),
            line(4, 2200, 2210, 2, 10, op="all", a=[], b=[], vc=1, vd=1)]
        for member in "ab":
            self.last[member] = [each["n"] for each in self.lines[:-1]]
        self.others = [{"m": machine, "t0": at, "t1": at + 10, "ok": True, "v": 1, "life": life, "seq": at}
                       for at in (150, 2150) for machine, life in (("c", "c7"), ("d", "d4"))]
        self.steps = "".join(f"change step={step} id=7 member={member}\n" for step, member in
                             [("held", "a"), ("held", "b"), ("joined", "c"), ("decided", "a"), ("decided", "b")])

    @property
    def last(self):
        return self.lines[-1]

    def cancelled(self):
        self.trial.update(state="aborted", said_done_ns=None, caller_exit=1)
        for each in self.lines:
            each.update(va=1, vb=1)
        return self

    def write(self, folder):
        name = self.plan["trial"] = self.trial["trial"]
        with open(folder / "plan.jsonl", "a", encoding="utf-8") as file:
            file.write(json.dumps(self.plan) + "\n")
        with open(folder / "trials.jsonl", "a", encoding="utf-8") as file:
            file.write(json.dumps(self.trial) + "\n")
        with gzip.open(folder / f"answers-{name}.jsonl.gz", "wt") as file:
            file.writelines(json.dumps(each) + "\n" for each in self.lines)
        if self.others is not None:
            with gzip.open(folder / f"others-{name}.jsonl.gz", "wt") as file:
                file.writelines(json.dumps(each) + "\n" for each in self.others)
        (folder / f"steps-{name}.txt").write_text(self.steps)


class Case(unittest.TestCase):
    def setUp(self):
        place = tempfile.TemporaryDirectory()
        self.addCleanup(place.cleanup)
        self.folder = Path(place.name)
        self.records = Records()

    def judged(self, *options):
        """The exit code and the report."""
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = whole.main([str(self.folder), *options])
        return code, json.loads(out.getvalue())

    def breaks(self, *rules):
        self.records.write(self.folder)
        code, said = self.judged()
        self.assertEqual((said["each"][0]["broken"], code), (list(rules), 1), said)
        self.assertEqual(said["each"][0]["unknown"], {}, "a broken record here must leave no doubt")

    def unknown(self, *rules):
        self.records.write(self.folder)
        code, said = self.judged()
        self.assertEqual((said["unknown"], said["passed"], code), (1, 0, 2), said)
        self.assertEqual(sorted(said["each"][0]["unknown"]), sorted(rules))

    def passes(self):
        self.records.write(self.folder)
        code, said = self.judged()
        self.assertEqual((said["passed"], code), (1, 0), said)
        return said["each"][0]


class Passes(Case):
    def test_a_committed_change(self):
        each = self.passes()
        self.assertEqual((each["answered"], each["unanswered"], each["longest_wait_ms"]), (9, 0, 0.00081))
        self.assertEqual(each["memory_of"], "abcd")

    def test_a_change_of_two_machines_without_a_machine_c(self):
        self.records.trial["members"].remove("c")
        del self.records.last["vc"]
        self.records.others = [each for each in self.records.others if each["m"] == "d"]
        each = self.passes()
        self.assertEqual((each["has_c"], each["memory_of"]), (False, "abd"))

    def test_without_a_machine_c_nobody_need_ask_the_others(self):
        self.records.trial["members"].remove("c")
        del self.records.last["vc"]
        self.records.others = None
        self.assertEqual(self.passes()["memory_of"], "ab")

    def test_commands_that_say_the_truth_or_nothing(self):
        self.records.trial["calls"] = [{"call": call, "exit": code} for call, code in
                                       (("begin", 0), ("commit", None), ("commit", 2), ("abort", 4), ("commit", 0))]
        self.passes()
        self.setUp()
        self.records.cancelled().trial["calls"] = [{"call": "abort", "exit": 0}, {"call": "commit", "exit": 1}]
        self.passes()

    def test_a_cancelled_change(self):
        self.records.cancelled()
        self.passes()

    def test_a_change_cancelled_before_c_was_asked_for(self):
        self.records.cancelled().trial["members"] = ["a", "b"]
        self.passes()

    def test_an_add_without_an_answer_may_be_there_or_not(self):
        self.records.lines[6:6] = [failed(5, 51, 1200, 1300), failed(6, 61, 1200, 1300)]
        self.records.last["a"].append(51)
        each = self.passes()
        self.assertEqual((each["unanswered"], each["unanswered_but_there"]), (2, 1))

    def test_an_old_answer_on_its_way_while_done_is_said(self):
        for each in self.records.lines[4:7]:
            each.update(va=1, vb=1, t1=DONE + 10)
        self.passes()

    def test_counts_of_requests_at_the_same_time_may_cross(self):
        first, second = self.records.lines[4:6]
        first["seq"], second["seq"] = second["seq"], first["seq"]
        self.passes()


class Broken(Case):
    """One record for each way to break a rule. It breaks that rule only."""

    def test_r1_an_answered_add_is_missing(self):
        for member in "ab":
            with self.subTest(member):
                self.setUp()
                self.records.last[member].remove(13)
                self.breaks("R1")

    def test_r1_an_add_is_there_twice(self):
        self.records.last["b"].append(13)
        self.breaks("R1")

    def test_r2_one_answer_with_two_versions(self):
        self.records.lines[4]["va"] = 1
        self.breaks("R2")

    def test_r2_the_members_end_on_the_other_side(self):
        self.records.cancelled().last.update(va=2, vb=2)
        self.breaks("R2")

    def test_r3_an_old_answer_after_a_new_one(self):
        self.records.lines[6].update(va=1, vb=1)
        self.breaks("R3")

    def test_r4_a_count_comes_twice(self):
        for field in ("seq", "seq_b"):
            with self.subTest(field):
                self.setUp()
                self.records.lines[5][field] = self.records.lines[4][field]
                self.breaks("R4")

    def test_r4_a_count_goes_back(self):
        for field in ("seq", "seq_b"):
            with self.subTest(field):
                self.setUp()
                self.records.lines[6][field] = 0
                self.breaks("R4")

    def test_r5_an_open_connection_is_lost(self):
        self.records.lines[5] = failed(2, 23, 1100, 1810)
        self.records.lines[8]["c"] = 5      # the client opens a new one
        self.breaks("R5")

    def test_r6_an_old_answer_after_done(self):
        for each in self.records.lines[4:7]:
            each["t1"] = DONE + 300
        self.records.lines[7].update(va=1, vb=1)
        self.records.last.update(t0=2400, t1=2410)
        self.breaks("R6")

    def test_r6_done_is_said_of_a_cancelled_change(self):
        for wrong in ({"said_done_ns": DONE}, {"caller_exit": 0}, {"calls": [{"call": "commit", "exit": 0}]}):
            with self.subTest(wrong):
                self.setUp()
                self.records.cancelled().trial.update(wrong)
                self.breaks("R6")

    def test_r6_cancelled_is_said_of_a_committed_change(self):
        for wrong in ({"caller_exit": 1}, {"calls": [{"call": "commit", "exit": 1}]},
                      {"calls": [{"call": "abort", "exit": 0}]}):
            with self.subTest(wrong):
                self.setUp()
                self.records.trial.update(wrong)
                self.breaks("R6")

    def test_r7_a_member_starts_again_without_its_memory(self):
        for field in ("life", "life_b"):
            with self.subTest(field):
                self.setUp()
                for each in self.records.lines[4:]:
                    each[field] = "e0"
                self.breaks("R7")

    def test_r7_machine_c_or_d_starts_again_without_its_memory(self):
        for machine in "cd":
            for cancelled in (False, True):
                with self.subTest(machine=machine, cancelled=cancelled):
                    self.setUp()
                    if cancelled:
                        self.records.cancelled()
                    next(each for each in self.records.others[2:] if each["m"] == machine)["life"] = "77"
                    self.breaks("R7")

    def test_r8_something_is_left_over(self):
        self.records.trial["left_over"] = ["copy of a"]
        self.breaks("R8")

    def test_r9_c_did_not_join(self):
        self.records.trial["members"].remove("c")
        self.breaks("R9")

    def test_r9_c_did_not_join_and_gives_no_answer(self):
        self.records.trial["members"].remove("c")
        self.records.last["vc"] = None
        self.breaks("R9")

    def test_r9_d_was_touched(self):
        self.records.trial["members"].append("d")
        self.breaks("R9")

    def test_r9_d_was_changed(self):
        self.records.last["vd"] = 2
        self.breaks("R9")


class Unknown(Case):
    """What the records do not show is never a pass."""

    def test_a_field_is_missing(self):
        for field, rules in {"began_ns": ["record"], "state": ["record"], "said_done_ns": ["R6"],
                             "left_over": ["R8"], "format": ["record"]}.items():
            with self.subTest(field):
                self.setUp()
                del self.records.trial[field]
                self.unknown(*rules)

    def test_an_answer_lacks_a_field(self):
        for field in ("c", "n", "op", "t0", "t1", "ok", "va", "vb", "life", "seq", "life_b", "seq_b"):
            with self.subTest(field):
                self.setUp()
                del self.records.lines[4][field]
                self.unknown("record", "R6", "R9")

    def test_the_change_has_not_ended(self):
        for state in ("holding", "open", "closing"):
            with self.subTest(state):
                self.setUp()
                self.records.trial["state"] = state
                self.unknown("record")

    def test_the_command_still_waits_for_a_server(self):
        self.records.trial.update(said_done_ns=None, caller_exit=2)
        self.unknown("R6")

    def test_no_last_read(self):
        self.records.lines.pop()
        self.unknown("R1", "R2", "R6", "R7", "R9")

    def test_the_last_read_is_too_early(self):
        self.records.last.update(t0=2125)
        self.unknown("R1", "R2", "R6", "R7", "R9")

    def test_the_last_read_does_not_show_d(self):
        del self.records.last["vd"]
        self.unknown("R9")

    def test_nobody_wrote_down_what_the_others_answered(self):
        self.records.others = None
        self.unknown("R7")

    def test_machine_c_or_d_goes_silent(self):
        for at, machine in ((2, "c"), (3, "d")):
            with self.subTest(machine=machine):
                self.setUp()
                self.records.others[at].update(ok=False, life=None)
                self.unknown("R7")

    def test_an_answer_of_the_others_lacks_a_field(self):
        for field in ("m", "t1", "ok", "life"):
            with self.subTest(field=field):
                self.setUp()
                del self.records.others[0][field]
                self.unknown("R7")

    def test_an_add_without_a_record(self):
        self.records.last["a"].append(99)
        self.unknown("R1")

    def test_two_adds_with_one_number(self):
        self.records.lines[5]["n"] = 13
        self.unknown("record", "R6", "R9")

    def test_no_connection_is_kept(self):
        for number, each in enumerate(self.records.lines):
            each["c"] = number
        self.unknown("R5")

    def test_a_kept_connection_goes_silent(self):
        self.records.lines[8]["c"] = 5
        self.records.lines[5]["t1"] = 1850
        self.unknown("R5")

    def test_no_answer_before_the_begin(self):
        self.records.plan["at_ns"], self.records.trial["began_ns"] = 40, 50
        self.unknown("record", "R5")

    def test_the_new_version_before_the_begin(self):
        for each in self.records.lines[:4]:
            each.update(va=2, vb=2)
        self.unknown("record")

    def test_the_members_are_not_known(self):
        for members in (None, "abc", [], ["c"], ["a", "b", "c", "m-81"]):
            with self.subTest(members):
                self.setUp()
                self.records.trial["members"] = members
                self.unknown("R9")

    def test_a_broken_rule_counts_more_than_an_unknown_one(self):
        self.records.lines.pop()
        self.records.trial["left_over"] = ["lock"]
        self.records.write(self.folder)
        code, said = self.judged()
        self.assertEqual((said["failed"], said["each"][0]["broken"], code), (1, ["R8"], 1))

    def test_a_file_is_missing_or_cut(self):
        self.records.write(self.folder)
        answers = self.folder / "answers-r1-001.jsonl.gz"
        data = answers.read_bytes()
        for spoil in (lambda: answers.write_bytes(data[:-20]), lambda: answers.write_bytes(data[:30] + b"x" * 40),
                      lambda: answers.write_bytes(b"{}"), answers.unlink):
            answers.write_bytes(data)
            spoil()
            self.assertEqual(self.judged()[0], 2)


class Promises(Case):
    """Memory and connections are judged only where we promise them, and counted elsewhere."""

    def lose_memory(self, promise):
        self.records.plan["promise"] = self.records.trial["promise"] = promise
        for each in self.records.lines[4:]:
            each["life"] = "e0"
        self.records.lines[5] = failed(2, 23, 1100, 1810)
        self.records.lines[8]["c"] = 5

    def test_inside_the_promise_lost_memory_is_a_failure(self):
        self.lose_memory("memory")
        self.breaks("R5", "R7")

    def test_at_a_random_moment_it_is_counted_and_not_judged(self):
        self.lose_memory("no mix")
        self.assertEqual(self.passes()["counted"], {"R5": "broken", "R7": "broken"})

    def test_at_a_random_moment_the_other_rules_are_judged(self):
        self.lose_memory("no mix")
        self.records.lines[4]["va"] = 1
        self.breaks("R2")

    def test_the_two_are_reported_apart(self):
        self.records.write(self.folder)
        self.records.trial["trial"] = "r1-002"
        self.lose_memory("no mix")
        self.records.write(self.folder)
        said = self.judged()[1]["promises"]
        self.assertEqual({name: (one["trials"], one["passed"], one["counted"]) for name, one in said.items()},
                         {"memory": (1, 1, {}), "no mix": (1, 1, {"R5": {"broken": 1}, "R7": {"broken": 1}})})

    def test_a_trial_without_a_promise(self):
        for promise in (None, "all", ["memory"]):
            with self.subTest(promise):
                self.setUp()
                self.records.plan["promise"] = self.records.trial["promise"] = promise
                self.unknown("record")

    def test_the_promise_changed_after_the_begin(self):
        for said, planned in (("no mix", "memory"), ("memory", "no mix")):
            with self.subTest(said):
                self.setUp()
                self.records.trial["promise"], self.records.plan["promise"] = said, planned
                self.unknown("record")

    def test_the_promise_was_not_written_down_before(self):
        for when in (BEGAN, None):
            with self.subTest(when):
                self.setUp()
                self.records.plan["at_ns"] = when
                self.unknown("record")

    def test_there_is_no_plan_or_two(self):
        self.records.write(self.folder)
        plan = self.folder / "plan.jsonl"
        for text in (plan.read_text() * 2, ""):
            plan.write_text(text)
            self.assertEqual(self.judged()[0], 2)
        plan.unlink()
        self.assertEqual(self.judged()[0], 2)


class Trials(Case):
    def test_a_planned_trial_without_a_result_is_unknown(self):
        self.records.write(self.folder)
        with open(self.folder / "plan.jsonl", "a", encoding="utf-8") as file:
            file.write(json.dumps({**self.records.plan, "trial": "r1-002"}) + "\n")
        code, said = self.judged()
        self.assertEqual((code, said["passed"], said["unknown"]), (2, 1, 1))

    def test_log_lines_are_counted_and_decide_nothing(self):
        self.records.write(self.folder)
        code, said = self.judged()
        self.assertEqual((code, said["steps_seen"]), (0, {"held": 1, "joined": 1, "decided": 1}))
        (self.folder / "steps-r1-001.txt").unlink()
        self.assertEqual(self.judged()[0], 0)

    def test_every_trial_that_began_counts(self):
        for name in ("r1-001", "r1-003"):
            self.records.trial["trial"] = name
            self.records.write(self.folder)
        (self.folder / "steps-r1-004.txt").touch()
        code, said = self.judged()
        self.assertEqual((code, said["trials"], said["passed"], said["unknown"]), (2, 4, 2, 2))
        self.assertEqual(self.judged("--trial", "r1-003")[0], 0)

    def test_two_lines_for_one_trial(self):
        self.records.write(self.folder)
        self.records.write(self.folder)
        code, said = self.judged()
        self.assertEqual((code, said["ok"]), (2, False))

    def test_the_same_trial_in_two_folders(self):
        self.records.write(self.folder)
        code, said = self.judged(str(self.folder))
        self.assertEqual((code, said["ok"]), (2, False))

    def test_no_trial(self):
        self.assertEqual(self.judged()[0], 2)
        (self.folder / "trials.jsonl").touch()
        self.assertEqual(self.judged()[0], 2)
        self.records.write(self.folder)
        self.assertEqual(self.judged("--trial", "r9-999")[0], 2)

    def test_a_name_cannot_lead_out_of_the_folder(self):
        self.records.trial["trial"] = "../r1-001"
        (self.folder / "trials.jsonl").write_text(json.dumps(self.records.trial) + "\n")
        self.assertEqual(self.judged()[0], 2)


if __name__ == "__main__":
    unittest.main()
