"""The trials write a true record, on a practice cluster with no machine.

Two things are not ours here and decide: the practice command and the judge, both by
Venkata. A door that lies breaks one rule on purpose. The judge must then find that rule in
the record: so the record shows what happened, also when it is wrong.
"""
import argparse
import gzip
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import borrowed  # noqa: E402
import kill  # noqa: E402
import place as places  # noqa: E402
import quiet  # noqa: E402
import record  # noqa: E402
import trial  # noqa: E402
import waits  # noqa: E402
import wave  # noqa: E402

KINDS = (*record.PROGRAMS, *record.SERVERS)


def practice(folder, *words, **more):
    """Runs trials on the practice cluster. Returns its exit code and what it said."""
    done = subprocess.run([sys.executable, "-B", str(HERE / "practice.py"), str(folder), *words], text=True, check=False,
                          env=os.environ | more, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=600)
    return done.returncode, done.stdout


def judged(folder):
    """What the judge says of a record."""
    done = subprocess.run([sys.executable, "-B", str(borrowed.part("checker/whole.py")), str(folder)],
                          capture_output=True, text=True, check=False)
    return json.loads(done.stdout)


def first_seed(good, number=2, kinds=KINDS):
    """A seed whose plan for this trial is as wanted."""
    return next(str(seed) for seed in range(2000) if good(kill.plan(seed, number, kinds)))


class Folder(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def rows(self, name="t"):
        return record.read(self.folder / name / "trials.jsonl")


class Trials(Folder):
    def test_each_kind_of_kill_is_survived_and_recorded(self):
        def go(kind):
            folder = self.folder / kind
            seed = first_seed(lambda plan: plan.asked == "commit" and not plan.aim or plan.promise == "no mix", kinds=(kind,))
            return practice(folder, "--trials", "2", "--seed", seed, "--kinds", kind)
        with ThreadPoolExecutor(3) as pool:
            for kind, (code, said) in zip(KINDS, pool.map(go, KINDS), strict=True):
                with self.subTest(kind):
                    self.assertEqual(code, 0, said)
                    self.assertEqual(record.problems(self.folder / kind), [])
                    found = judged(self.folder / kind)
                    self.assertEqual((found["passed"], found["trials"]), (2, 2), found)

    def test_each_broken_rule_is_in_the_record(self):
        rules = [f"R{number}" for number in range(1, 10)]
        with ThreadPoolExecutor(3) as pool:
            list(pool.map(lambda rule: practice(self.folder / rule, "--trials", "1", PRACTICE_LIE=rule), rules))
        for rule in rules:
            with self.subTest(rule):
                self.assertIn(rule, judged(self.folder / rule)["each"][0]["broken"])
                self.assertEqual(record.problems(self.folder / rule), [])

    def test_the_real_client_fits(self):
        """Its times and its last read, with our times and the judge."""
        code, said = practice(self.folder / "t", "--trials", "2", "--client", str(borrowed.part("demo/change/client.py")))
        self.assertEqual(code, 0, said)
        self.assertEqual(record.problems(self.folder / "t"), [])
        self.assertEqual(judged(self.folder / "t")["passed"], 2)
        # The small client leaves `err` out of a good line. So it was not that one that ran.
        others = record.read(next((self.folder / "t").glob("others-*")))
        self.assertTrue(any(row["ok"] and "err" in row for row in others))

    def test_all_named_goes_without_ripple(self):
        """Nobody has to find c then, and the record says so: it is no proof of the ripple."""
        code, said = practice(self.folder / "t", "--trials", "2", "--kinds", "none", "--all-named")
        self.assertEqual(code, 0, said)
        self.assertEqual(record.problems(self.folder / "t"), [])
        self.assertEqual(judged(self.folder / "t")["passed"], 2)
        self.assertEqual([(row["ripple"], row["kind"], row["members"]) for row in self.rows()],
                         [(False, "none", ["a", "b", "c"])] * 2)
        last = [one for one in record.read(self.folder / "t" / "answers-r1-001.jsonl.gz") if one["op"] == "all"][-1]
        self.assertEqual((last["vc"], last["vd"]), (2, 1))

    def test_a_trial_that_was_helped_is_never_counted(self):
        for more, good in (({}, True), ({"PRACTICE_HELP": "a setting"}, False)):
            folder = self.folder / str(good)
            self.assertEqual(practice(folder, "--trials", "1", **more)[0], 0)
            self.assertEqual(judged(folder)["passed"], 1)           # the judge alone does not see it
            self.assertEqual(record.not_counted(folder) == [], good)
            self.assertEqual(record.main(["counts", str(folder)]), 0 if good else 1)
        record.begin(self.folder / "True", "r1-002", "memory")
        record.close(self.folder / "True")
        self.assertEqual(len(record.not_counted(self.folder / "True")), 1)     # nobody looked

    def test_each_customer_asks_again_after_the_end(self):
        """Without it a connection may be silent after "done", and nobody knows if it lives."""
        self.assertEqual(practice(self.folder / "t", "--trials", "1")[0], 0)
        row, last = self.rows()[0], {}
        with gzip.open(next((self.folder / "t").glob("answers-*.jsonl.gz")), "rt") as file:
            for line in map(json.loads, file):
                last.setdefault(line["c"], []).append(line["t1"])
        kept = [max(times) for times in last.values() if len(times) > 1]
        self.assertTrue(kept)
        self.assertGreater(min(kept), row["said_done_ns"] + 200_000_000)

    def test_the_time_limit_is_given_and_told(self):
        self.assertEqual(practice(self.folder / "t", "--trials", "1")[0], 0)
        self.assertEqual(self.rows()[0]["limit_s"], 30)
        self.assertEqual(self.rows()[0]["called_off"], [])
        self.assertEqual(places.TwoServers.limit, 120)
        made = trial.Trial(self.folder, "x-001", kill.Plan(1, "commit", "none", None), places.TwoServers(None),
                           argparse.Namespace(all_named=True, seed=1, asleep=False, no_reset=False))
        made.machines = {"a": "1", "b": "2", "c": "3"}
        self.assertEqual(made.caller_words("me")[7:13], ["named", "120", "1", "2", "3", "--"])

    def test_each_command_and_the_kill_are_printed_as_they_happen(self):
        seed = first_seed(lambda plan: plan.aim == "copied" and plan.asked == "commit", kinds=("worker",))
        said = practice(self.folder / "t", "--trials", "2", "--seed", seed, "--kinds", "worker")[1]
        self.assertEqual(self.rows()[1]["kind"], "worker")
        second = said[re.search(r"^== \S+-002 begins$", said, re.MULTILINE).end():]
        order = [second.index(word) for word in ("$ vx change begin ", "  KILL: worker (", "$ vx change commit ")]
        self.assertEqual(order, sorted(order))

    def test_another_build_is_not_counted(self):
        self.assertEqual(practice(self.folder / "t", "--trials", "1")[0], 0)
        self.assertEqual(self.rows()[0]["build"], "practice")
        for build, code in (("practice", 0), ("e6a00493cdc63c17", 1)):
            self.assertEqual(record.main(["counts", str(self.folder / "t"), build]), code)

    def test_the_judge_reads_each_word_of_our_calls(self):
        """One caller of several that hears a false word is enough, whatever caller_exit says."""
        seed = first_seed(lambda plan: plan.asked == "abort", kinds=("caller",))
        self.assertEqual(practice(self.folder / "t", "--trials", "2", "--seed", seed, "--kinds", "caller")[0], 0)
        self.assertEqual(judged(self.folder / "t")["passed"], 2)
        good = self.rows()
        self.assertEqual([row["state"] for row in good], ["done", "aborted"])
        for number, call, code in ((0, "commit", 1), (0, "abort", 0), (1, "commit", 0)):
            rows = json.loads(json.dumps(good))
            rows[number]["calls"].append({"who": "x", "call": call, "t0": 1, "t1": 2, "exit": code, "state": None})
            (self.folder / "t" / "trials.jsonl").write_text("".join(json.dumps(row) + "\n" for row in rows))
            self.assertEqual(record.problems(self.folder / "t"), [])
            self.assertEqual(judged(self.folder / "t")["each"][number]["broken"], ["R6"], (call, code))

    def test_a_false_done_is_in_the_record(self):
        """The planted fault of the fake: success while a server is silent."""
        seed = first_seed(lambda plan: plan.aim == "window B", kinds=("power",))
        code, said = practice(self.folder / "t", "--trials", "2", "--seed", seed, "--kinds", "power",
                              FAKE_PLANT="early-done", FAKE_WAIT="0.2")
        self.assertEqual(code, 0, said)
        row = self.rows()[1]
        done = next(one for one in row["calls"] if one["call"] == "commit" and one["exit"] == 0)
        self.assertEqual(done["state"], "committed")         # told as it was: 0, and not done

    def test_window_b_loses_a_server_that_has_no_ticket(self):
        seed = first_seed(lambda plan: plan.aim == "window B", kinds=("power",))
        code, said = practice(self.folder / "t", "--trials", "2", "--seed", seed, "--kinds", "power")
        self.assertEqual(code, 0, said)
        row = self.rows()[1]
        self.assertEqual((row["kind"], row["promise"], row["state"]), ("power", "memory", "done"))
        steps = (self.folder / "t" / f"steps-{row['trial']}.txt").read_text()
        taken = [line for line in steps.splitlines() if "step=taken" in line]
        self.assertTrue(taken, "the other server took nothing over, so the loss was not in the window")

    def test_a_trial_program_that_is_killed_leaves_a_line(self):
        words = [sys.executable, "-B", str(HERE / "practice.py"), str(self.folder / "t"), "--trials", "3"]
        program = subprocess.Popen(words, stdout=subprocess.DEVNULL, start_new_session=True)
        while not (self.folder / "t" / "plan.jsonl").exists():
            time.sleep(0.01)
        os.killpg(program.pid, signal.SIGKILL)
        program.wait()
        self.assertNotEqual(record.problems(self.folder / "t"), [])
        self.assertEqual(len(record.close(self.folder / "t")), 1)
        self.assertEqual(record.close(self.folder / "t"), [])
        found = judged(self.folder / "t")
        self.assertEqual((found["ok"], found["unknown"], found["passed"]), (False, 1, 0))


class Plans(unittest.TestCase):
    def test_a_seed_gives_the_same_plans_again(self):
        first, again = ([kill.plan(5, number, KINDS) for number in range(1, 200)] for _ in range(2))
        self.assertEqual(first, again)
        self.assertNotEqual(first, [kill.plan(6, number, KINDS) for number in range(1, 200)])

    def test_half_of_the_program_kills_aim_and_every_step_is_aimed_at(self):
        plans = [kill.plan(1, number, record.PROGRAMS) for number in range(1, 1001)]
        hit = [plan for plan in plans if plan.kind != "none"]
        self.assertAlmostEqual(sum(plan.aim is not None for plan in hit) / len(hit), 0.5, delta=0.06)
        self.assertEqual({plan.aim for plan in hit} - {None}, set(kill.COMMIT_STEPS))
        self.assertAlmostEqual(sum(plan.asked == "abort" for plan in plans) / len(plans), 0.25, delta=0.05)

    def test_nothing_is_aimed_at_a_step_that_cannot_come(self):
        """Nobody joins when all machines are named, and a kill that waits for it never happens."""
        aims = {never: {kill.plan(seed, 2, record.PROGRAMS, never=never).aim for seed in range(500)} for never in ((), ("joined",))}
        self.assertEqual(aims[()] - aims["joined",], {"joined"})

    def test_a_server_loss_says_before_what_is_promised(self):
        plans = [kill.plan(1, number, record.SERVERS) for number in range(1, 400)]
        for plan in plans:
            if plan.kind != "none":
                self.assertEqual(plan.promise, "memory" if plan.aim in record.WINDOWS else "no mix")
        self.assertEqual({plan.aim for plan in plans} & set(record.WINDOWS), set(record.WINDOWS))


class Because(unittest.TestCase):
    SAID = "mch_0b tried to reach 10.64.0.5: mch_0c cannot join: it does not run"

    def test_it_is_kept_without_ids_and_addresses(self):
        kept = trial.plain(self.SAID, {"mch_0c": "c"})
        self.assertEqual(kept, "a copy tried to reach an address: c cannot join: it does not run")
        self.assertTrue(record.TRIAL["because"](kept))
        self.assertIsNone(trial.plain(None, {}))

    def test_the_validator_refuses_the_rest(self):
        for said in (self.SAID, "mch_0b stopped", "no way to 10.64.0.5"):
            self.assertFalse(record.TRIAL["because"](said), said)


class WhileCalled(unittest.TestCase):
    """The worker or control dies while a copy calls the machine that sleeps."""

    def test_the_plan_waits_for_the_call_and_asks_for_a_commit(self):
        plans = [kill.while_called(7, number, ("worker", "control")) for number in range(1, 30)]
        hits = [plan for plan in plans if plan.kind != "none"]
        self.assertEqual({plan.kind for plan in hits}, {"worker", "control"})
        self.assertEqual({(plan.aim, plan.asked) for plan in hits}, {("called", "commit")})
        self.assertEqual([plan.number for plan in plans if plan.kind == "none"], [1, 11, 21])

    def test_it_waits_until_a_command_runs_in_a_copy(self):
        with tempfile.TemporaryDirectory() as folder:
            plan, off = kill.Plan(2, "commit", "worker", "called"), threading.Event()
            gate, calls = kill.Gate(Path(folder), plan), Path(folder) / "calls"
            self.assertFalse(gate.called(off, time.monotonic() + 0.1))
            calls.write_text('{"who": "x", "call": "status", "t0": 1}\n')
            self.assertFalse(gate.called(off, time.monotonic() + 0.1))
            calls.write_text('{"who": "x", "call": "exec", "t0": 1}\n')
            self.assertTrue(gate.called(off, time.monotonic() + 0.1))


class Waits(unittest.TestCase):
    def test_each_end_is_told_apart(self):
        for state, kind, because, end in (
                ("done", "worker", None, "committed"), ("committed", "none", None, "committed"),
                ("aborted", "worker", "asked", "cancelled as asked"),
                ("aborted", "worker", "the time limit has passed", "cancelled by the limit after a kill"),
                ("aborted", "none", "the time limit has passed", "cancelled by the limit, nothing killed"),
                ("aborted", "worker", "the copy of a stopped or could not be held", "cancelled for another reason"),
                ("aborted", "none", None, "cancelled for another reason"), ("unknown", "control", None, "not known")):
            self.assertEqual(waits.ending({"state": state, "kind": kind, "because": because}), end)

    def test_a_wait_is_split_where_the_machines_opened(self):
        second = 10 ** 9
        steps = "".join(f"{at * second} change step={step} id=x member={member}\n" for at, step, member in (
            (2, "held", "a"), (5, "opened", "a"), (6, "opened", "b"), (30, "opened", "a"), (30, "opened", "b")))
        at = waits.opened(steps)                    # a worker that starts again tells old steps at 30
        self.assertEqual(at, 6 * second)
        self.assertIsNone(waits.opened(steps.splitlines()[1]))
        lines = [{"ok": ok, "t0": t0 * second, "t1": t1 * second} for ok, t0, t1 in ((True, 1, 7), (True, 2, 14), (False, 1, 90))]
        self.assertEqual(waits.split(lines, 0, at), {"all": 12.0, "until_open": 4.0, "after_open": 8.0})
        self.assertEqual(waits.split(lines[:1], 0, 9 * second), {"all": 6.0, "until_open": 6.0, "after_open": 0.0})
        self.assertIsNone(waits.split(lines[2:], 0, at))


class Waves(unittest.TestCase):
    def wave(self, **group):
        return wave.matrix({"seed": 1, "build": "b", "runners": [{"count": 1, "minutes": 1, **group}]})

    def test_a_real_wave_says_who_finds_machine_c(self):
        for how, word in (("named", "--all-named"), ("ripple", ""), ("asleep", "--asleep")):
            self.assertEqual(self.wave(what="one", how=how)[0]["how"], word)
        self.assertEqual(self.wave(what="stock")[0]["how"], "")
        self.assertEqual(self.wave(what="one", how="named", reset=False)[0]["how"], "--all-named --no-reset")
        self.assertEqual(self.wave(what="one", how="ripple", reset=False)[0]["how"], "--no-reset")
        with self.assertRaises(SystemExit):         # a real wave must name its build
            wave.matrix({"seed": 1, "runners": [{"what": "one", "how": "named", "count": 1, "minutes": 1}]})
        for bad in ({"what": "one"}, {"what": "two", "how": "maybe"}, {"what": "stock", "how": "named"}):
            with self.assertRaises(SystemExit):
                self.wave(**bad)


class OldSteps(unittest.TestCase):
    """A worker that starts again tells the steps of all changes again, also of those long ended."""

    def setUp(self):
        said = ["step=decided id=old member=m9 side=old", "step=held id=old member=m8", "step=held id=ours member=m1",
                "step=copied id=ours member=m7"]
        self.steps = kill.Steps([["printf", "%s\\n", *(f"1.{n} change {one}" for n, one in enumerate(said))]], {"m1", "m2"})
        self.addCleanup(self.steps.stop)
        self.assertTrue(self.steps.wait_for("held", 1, 0, threading.Event()))

    def test_no_kill_is_aimed_at_an_old_step(self):
        never = threading.Event()
        threading.Timer(0.3, never.set).start()
        self.assertFalse(self.steps.wait_for("decided", 1, 0, never))
        self.assertEqual(self.steps.took("held", 0), {"m1"})
        self.assertEqual(self.steps.last(time.monotonic_ns(), 0), "held")

    def test_a_strange_machine_in_our_change_is_still_told(self):
        text = self.steps.lines(0, {"m1": "a", "m2": "b"}, "r1-001", {"ours"})
        self.assertEqual([line.split(" ", 2)[2] for line in text.splitlines()],
                         ["step=held id=r1-001 member=a", "step=copied id=r1-001 member=?"])


class CalledOff(unittest.TestCase):
    """A machine "could not be held": only the worker's log tells why."""

    def test_the_words_of_the_worker_are_kept_for_our_machines(self):
        says = "1.{} \x1b[33m WARN\x1b[0m virtax_worker::work: the hibernation is called off: {} \x1b[3mid\x1b[0m\x1b[2m=\x1b[0m{}"
        steps = kill.Steps([["printf", "%s\\n", says.format(1, "no state of mch_0a1 at 10.0.0.7: gone", "mch_0a1"),
                             says.format(2, "another", "mch_0b2"), "1.3 change step=held id=x member=mch_0a1"]], {"mch_0a1"})
        self.addCleanup(steps.stop)
        self.assertTrue(steps.wait_for("held", 1, 0, threading.Event()))
        found = trial.called_off(steps.off, 0, {"mch_0a1": "a"})
        self.assertEqual(found, ["a: no state of a at an address: gone"])
        self.assertEqual(trial.called_off(steps.off, time.monotonic_ns(), {"mch_0a1": "a"}), [])


class WindowB(unittest.TestCase):
    """The order in which the lab works decides if a ticket is possible."""

    class Place:
        def __init__(self):
            self.did = []

        def members_on(self, _):
            return {"m"}

        def expected(self):
            return {"m", "n"}

        def stop_worker(self, number):
            self.did.append(f"stop {number}")

        def go_on(self, number):
            self.did.append(f"go on {number}")

        def hit(self, *_):
            self.did.append("lose")
            return "worker-0"

        def undo(self, *_):
            self.did.append("back")

    def go(self, folder, decided):
        place = self.Place()
        plan = kill.Plan(2, "commit", "power", "window B", target=0)
        gate = kill.Gate(Path(folder), plan)
        (Path(folder) / "at-changed").touch()
        steps = kill.Steps([], {"m", "n"})
        steps._add("change step=closed id=x member=m")
        members = [{"machine": machine, "state": "copied"} for machine in "mn"]
        asked = []

        def status():
            asked.append(1)
            return {"state": "open", "members": members} if len(asked) == 1 else {"state": decided(place) and "committed"}
        killer = kill.Killer(plan, steps, place, 0, 1, gate, status)
        killer.run()
        return place.did, killer

    def test_both_workers_stand_still_before_a_decision_is_possible(self):
        with tempfile.TemporaryDirectory() as folder:
            did, killer = self.go(folder, lambda place: "go on 1" in place.did)
        self.assertEqual(did, ["stop 1", "stop 0", "go on 1", "lose", "back"])
        self.assertIsNone(killer.error)

    def test_a_decision_that_came_too_early_is_no_kill(self):
        with tempfile.TemporaryDirectory() as folder:
            did, killer = self.go(folder, lambda place: True)
        self.assertNotIn("lose", did)
        self.assertEqual((killer.hit_ns, did[-1]), (None, "go on 0"))
        self.assertIn("decided while", killer.error)


class LateKill(unittest.TestCase):
    """A kill can land when the change has ended, and the trial asked already."""

    def go(self, hits):
        asked = []
        one = object.__new__(trial.Trial)
        one.plan = kill.Plan(2, "commit", "control", "ticket", nth=1)
        one.killer = kill.Killer(one.plan, None, None, 0, 1, None, None)
        one.until_ended = lambda began: asked.append(one.killer.hit_ns)

        def killed():
            one.killer.cancelled.wait(5)            # the kill is under way while the trial gives up waiting
            one.killer.hit_ns = 7 if hits else None
            one.killer.back.set()
        threading.Thread(target=killed, daemon=True).start()
        one.after_the_end(1, 1)
        return asked

    def test_it_is_asked_again_after_it(self):
        self.assertEqual(self.go(True), [7])

    def test_without_a_kill_nobody_asks_again(self):
        self.assertEqual(self.go(False), [])


class Quiet(unittest.TestCase):
    def test_no_customer_asks_machine_c(self):
        """It sleeps, and would leave each of them without an answer."""
        real = quiet.load(borrowed.part("demo/change/client.py"))
        who = [words[1:] for words in real.Client.customers(mock.Mock(), None)]
        calm = [words[1:] for words in quiet.calm(real.Client).customers(mock.Mock(), None)]
        self.assertEqual((who.count(("c",)), calm.count(("c",)), calm.count(("d",))), (1, 0, 1))
        self.assertEqual(len(calm), len(who) - 1)


class Records(Folder):
    def good(self):
        return {**record.empty("r1-001", ""), "seed": 1, "shape": "1 server"}

    def test_each_field_is_looked_at(self):
        self.assertEqual(record.trial_problems(self.good()), [])
        for field in record.TRIAL:
            row = self.good()
            del row[field]
            self.assertTrue(record.trial_problems(row), field)
            self.assertTrue(record.trial_problems(self.good() | {field: {"strange": 1}}), field)

    def test_a_verdict_of_our_own_is_refused(self):
        for verdict in ("passed", "failed", "unknown"):
            self.assertTrue(record.trial_problems(self.good() | {"verdict": verdict}))

    def test_a_kill_that_did_not_happen_is_not_counted(self):
        self.assertTrue(record.trial_problems(self.good() | {"planned": "worker", "kind": "worker"}))
        self.assertTrue(record.trial_problems(self.good() | {"hit_ns": 5, "step_at_hit": "held"}))

    def test_the_time_of_day_is_refused(self):
        """It can be set back during a test. A record with it is not counted."""
        now = time.time_ns()
        for field in ("began_ns", "hit_ns", "said_done_ns"):
            self.assertTrue(any(field in problem for problem in record.trial_problems(self.good() | {field: now})), field)
        call = {"who": "x", "call": "begin", "t0": now, "t1": now, "exit": 0}
        self.assertTrue(any("calls" in problem for problem in record.trial_problems(self.good() | {"calls": [call]})))
        self.assertIsNotNone(record.answer_problem({"c": 1, "n": 1, "op": "add", "t0": now, "t1": now, "ok": False, "err": "x"}))

    def test_no_name_is_used_twice(self):
        record.begin(self.folder, "r1-001", "memory")
        with self.assertRaises(ValueError):
            record.begin(self.folder, "r1-001", "no mix")

    def test_answers_that_are_not_as_agreed(self):
        good = {"c": 1, "n": 1, "op": "add", "t0": 1, "t1": 2, "ok": True, "va": 1, "vb": 2, "life": "x", "seq": 1,
                "life_b": "y", "seq_b": 1, "err": None}
        self.assertIsNone(record.answer_problem(good))
        for field in set(good) - {"err"}:
            self.assertIsNotNone(record.answer_problem({key: value for key, value in good.items() if key != field}), field)
        last = good | {"op": "all", "a": [1], "b": [1], "vc": None, "vd": 1}
        self.assertIsNone(record.answer_problem(last))
        for field in ("a", "b", "vc", "vd"):
            self.assertIsNotNone(record.answer_problem({key: value for key, value in last.items() if key != field}), field)
        self.assertIsNone(record.answer_problem({**good, "ok": False, "err": "lost"}))


if __name__ == "__main__":
    unittest.main()
