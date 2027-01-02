"""When something is killed, and what is read from the record afterwards."""
import sys
import tempfile
import threading
import time
import types
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import kill  # noqa: E402
import record  # noqa: E402
import trial  # noqa: E402
import waits  # noqa: E402

KINDS = (*record.PROGRAMS, *record.SERVERS)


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


class AfterAHang(unittest.TestCase):
    """ripple3-015: nothing was wrong with its change, but it could not end while the one before hung."""

    def made(self, ended):
        class Made:
            """A trial whose change ends as told."""
            def __init__(self, folder, name, plan, place, options):
                self.why, self.row = [], {"asked": "commit", "planned": "none", "target": None, "step_at_hit": None, "calls": [],
                                          "state": "done", "left_over": [], "why": "", "ended": ended.pop(0)}

            def run(self, length):
                return length

            def end(self):
                pass
        return Made

    def test_no_later_trial_runs_on_a_cluster_with_a_change_that_hangs(self):
        place = types.SimpleNamespace(kinds=("worker",), clean=lambda: [])
        options = types.SimpleNamespace(minutes=1, kinds="", trials=5, seed=1, prefix="x", all_named=True)
        for ended, began in (([True, False, True, True, True], 2), ([True, None, True, True, True], 5)):
            with tempfile.TemporaryDirectory() as folder:
                trial.several(Path(folder), place, options, self.made(list(ended)))
                self.assertEqual(len(record.read(Path(folder) / "plan.jsonl")), began)


class Early(unittest.TestCase):
    """How often a kill costs the change can only be counted where a change can still be lost."""

    def test_each_kill_is_planned_before_the_decision_of_a_commit(self):
        plans = [kill.early(5, number, ("worker",), never=("joined",)) for number in range(1, 200)]
        self.assertEqual({plan.asked for plan in plans}, {"commit"})
        hits = [plan for plan in plans if plan.kind != "none"]
        self.assertEqual({plan.aim for plan in hits}, {None, "held", "saved", "copied", "closed"})
        self.assertTrue(all(plan.after < 0.85 for plan in hits if not plan.aim))
        self.assertEqual(len(hits), 199 - 20)
        self.assertEqual(plans, [kill.early(5, number, ("worker",), never=("joined",)) for number in range(1, 200)])

    def test_late_kills_come_while_the_decision_is_carried_out(self):
        plans = [kill.late(5, number, ("worker",)) for number in range(1, 200)]
        self.assertEqual({plan.aim for plan in plans if plan.kind != "none"}, {"decided", "ticket", "opened"})
        self.assertEqual({plan.asked for plan in plans}, {"commit"})

    def test_a_loss_is_counted_by_the_time_of_the_decision(self):
        row = {"asked": "commit", "kind": "worker", "hit_ns": 50, "state": "aborted", "because": "the time limit has passed"}
        steps = "40 change step=saved id=x-1 member=a\n{} change step=decided id=x-1 member=a side=old\n"
        self.assertEqual(waits.could_be_lost(row, steps.format(60)), True)
        self.assertEqual(waits.could_be_lost(row, steps.format(45)), False)
        self.assertEqual(waits.could_be_lost({**row, "asked": "abort"}, steps.format(60)), False)
        self.assertEqual(waits.could_be_lost({**row, "kind": "none", "hit_ns": None}, steps.format(60)), False)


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


class CalledOff(unittest.TestCase):
    """A machine "could not be held": only the worker's log tells why."""

    def test_the_words_of_the_worker_are_kept_for_machines_and_their_copies(self):
        says = "1.{} \x1b[33m WARN\x1b[0m virtax_worker::work: the hibernation is called off: {} \x1b[3mid\x1b[0m\x1b[2m=\x1b[0m{}"
        steps = kill.Steps([["printf", "%s\\n", says.format(1, "no state of mch_0a1 at 10.0.0.7: gone", "mch_0a1"),
                             says.format(2, "another", "mch_0b2"), "1.3 change step=held id=x member=mch_0a1"]], {"mch_0a1"})
        self.addCleanup(steps.stop)
        self.assertTrue(steps.wait_for("held", 1, 0, threading.Event()))
        found = trial.called_off(steps.off, 0, {"mch_0a1": "a"})
        self.assertEqual(found, ["a: no state of a at an address: gone", "a copy: another"])
        self.assertEqual(trial.called_off(steps.off, time.monotonic_ns(), {"mch_0a1": "a"}), [])


if __name__ == "__main__":
    unittest.main()
