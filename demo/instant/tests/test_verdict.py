"""How one future of demo/instant gets its verdict, and that it is killed where the
device says. Run: python3 -m unittest discover -s demo/instant/tests

nginx, its customers, Linux's trace of a program and /dev/qpu0 are stand-ins here."""
import contextlib
import io
import json
import signal
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

HERE = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(HERE), str(HERE.parent / "upgrade")]
import held  # noqa: E402
import instant  # noqa: E402

Upgrade = instant.Upgrade
STEPS = ["open a", "write a", "rename a"]
AGAIN = ["open b", "write b"]
KILLED = -signal.SIGKILL
STOPPED = 0x7f
CALL = (signal.SIGTRAP | 0x80) << 8 | STOPPED       # a program stands before a system call
NEW_CHILD = signal.SIGSTOP << 8 | STOPPED


class Held(unittest.TestCase):
    """The program is stopped at each step, and everything of it is killed at the right one."""

    def run_it(self, events, at):
        """`events`: what Linux says, one after the other, as (process, status, step)."""
        events, self.resumed, self.killed, now = iter(events), [], [], {}

        def waited(_pid, _options):
            pid, status, now["step"] = next(events)
            return pid, status
        namer = SimpleNamespace(step=lambda pid, number: now["step"])
        with mock.patch.multiple(held.steps, _start=lambda *_, **__: SimpleNamespace(pid=10, returncode=None),
                                 Namer=lambda _: namer, _entered=lambda _: (1,),
                                 _resume=lambda pid, _: self.resumed.append(pid)), \
                mock.patch.object(held.os, "waitpid", waited), \
                mock.patch.object(held.os, "kill", lambda pid, how: self.killed.append((pid, how))):
            return held.run(["x"], {}, at)

    def test_the_whole_program_is_killed_at_the_step_and_goes_no_further(self):
        seen = []

        def at(number, step, processes):
            seen.append((number, step, sorted(processes)))
            return number == 2
        ended = self.run_it([(10, CALL, "open a"), (11, NEW_CHILD, "no step"), (10, CALL, None), (11, CALL, "write a"),
                             (11, signal.SIGKILL, None), (10, signal.SIGKILL, None)], at)
        self.assertEqual(ended, (["open a", "write a"], KILLED))
        self.assertEqual(seen, [(1, "open a", [10]), (2, "write a", [10, 11])])
        self.assertEqual(sorted(self.killed), [(10, signal.SIGKILL), (11, signal.SIGKILL)])
        self.assertEqual(self.resumed, [10, 11, 10])      # and not the one that was killed

    def test_one_that_nobody_kills_ends_with_its_own_code_once_all_of_it_ended(self):
        ended = self.run_it([(10, CALL, "open a"), (11, NEW_CHILD, None), (10, 3 << 8, None), (11, CALL, "write a"),
                             (11, 0, None)], lambda *_: False)
        self.assertEqual((ended, self.killed), ((["open a", "write a"], 3), []))


class Customers:
    """Stands in for the customers of nginx: `cut` and `main` are what they find wrong."""

    def __init__(self, cut=(), main=()):
        self.cut, self.main, self.old = list(cut), list(main), [1]

    def cut_off(self):
        return list(self.cut)

    def main_process(self):
        return list(self.main)


class Device:
    """Gives these answers, in turn."""

    def __init__(self, *answers):
        self.answers, self.asked, self.said = list(answers), [], []
        self.qpu = SimpleNamespace(verdict=lambda *words: self.said.append(words))

    def asks(self, _model, _number):
        return True

    def draw(self, model):
        self.asked.append(model)
        return self.answers.pop(0)


class Commands(unittest.TestCase):
    def test_each_kind_of_upgrade_has_its_command(self):
        twice = instant.command("twice", 7)
        self.assertEqual(twice[-3:], ["apply", "--pid", "7"])
        self.assertTrue(twice[-4].endswith("/twice.py"))
        # `slip` is the good upgrade with a process that moves: only the look is to notice it.
        self.assertEqual(instant.command("slip", 7), instant.mission.command("now", 7))
        self.assertEqual(instant.command("before", 7), instant.mission.command("before", 7))


class Begun(unittest.TestCase):
    """nginx before the upgrade, and the look at it on both sides of a save."""

    def begin(self, *processes):
        """What start_nginx gives when nginx has these processes, one look after the other."""
        left, clock, pid = list(processes), [0.0], mock.Mock(read_text=lambda: "7\n")

        def sleep(seconds):
            clock[0] += seconds
        server = SimpleNamespace(processes=lambda: left.pop(0) if len(left) > 1 else left[0])
        with mock.patch.multiple(instant, PID_FILE=pid, time=SimpleNamespace(monotonic=lambda: clock[0], sleep=sleep)), \
                mock.patch.object(instant.mission, "Server", lambda number: server), \
                mock.patch.object(instant.subprocess, "run") as self.ran:
            return instant.start_nginx()

    def test_it_has_begun_with_its_main_process_and_two_workers(self):
        self.assertEqual(self.begin([7], [7, 8], [7, 8, 9]), 7)
        self.ran.assert_called_once_with(["nginx"], check=True)
        with self.assertRaisesRegex(SystemExit, "did not start"):
            self.begin([7, 8])

    def test_its_customers_have_an_answer_before_anything_is_tried(self):
        customers, server = mock.Mock(), mock.Mock(processes=lambda: [7, 8, 9])
        with mock.patch.object(instant, "start_nginx", return_value=7), \
                mock.patch.multiple(instant.mission, Server=lambda _: server, Customers=lambda _: customers):
            made = Upgrade("now", "a device")
        customers.ask_before.assert_called_once_with()
        self.assertEqual((made.nginx, made.names, made.facts), ([7, 8, 9], {7: "master", 8: "worker 1", 9: "worker 2"}, {}))

    def test_what_changed_since_the_save_is_named_by_the_copy(self):
        before = {"nginx": [], "upgrade": [], "agent_in": [], "on": False, "files": {}}
        made, signals = Upgrade.__new__(Upgrade), []
        made.nginx, made.facts, made.device = [7, 8], {}, SimpleNamespace(draw=lambda _: 4)
        for how, moved in (("now", False), ("slip", True)):
            made.how = how
            with mock.patch.multiple(instant.look, at_rest=lambda *_: before, look=lambda *_: {**before, "on": how == "slip"}), \
                    mock.patch.object(instant.os, "kill", lambda *words: signals.append(words)):
                self.assertEqual(made.saved("here", 3, "open x", {10}), 4)
            fact = made.facts["here"]
            self.assertEqual((fact["step"], fact["name"], fact["answer"], fact["changed"]), (3, "open x", 4, ["on"] if moved else []))
        self.assertEqual(signals, [(8, signal.SIGSTOP), (8, signal.SIGCONT)])
        self.assertEqual(len(fact["marker"]), 16)

    def test_the_device_is_asked_by_the_name_of_the_question(self):
        asked = []
        with mock.patch.dict(sys.modules, qpu=SimpleNamespace(Qpu=lambda: SimpleNamespace(draw=lambda name: asked.append(name) or [2]))):
            device = instant.Device()
        self.assertEqual((device.draw("place"), asked, device.asks("here", 1)), (2, ["place"], True))

    def test_a_slow_reporter_is_slow_only_when_asked_for(self):
        for seconds, calls in ((None, []), (3.0, [3.0])):
            slow = []
            device = SimpleNamespace(draw=lambda _: 5)
            with mock.patch.multiple(instant, Device=lambda: device, slow_reporter=slow.append, own_randomness=lambda _: None,
                                     Upgrade=mock.Mock(side_effect=SystemExit("far enough"))), self.assertRaises(SystemExit):
                instant.many("now", 2, seconds)
            self.assertEqual(slow, calls)


class Verdict(unittest.TestCase):
    def setUp(self):
        state = {"nginx": [], "upgrade": [], "agent_in": [True], "on": True, "files": {}}
        self.seconds, self.code, self.steps = [], None, {"first": STEPS, "here": STEPS, "again": AGAIN}
        self.again = ([], [])
        crash = SimpleNamespace(facts=lambda: {"hidden": False})
        for where, name, other in (
                (instant.look, "look", lambda *_: dict(state)), (instant.look, "at_rest", lambda *_: dict(state)),
                (instant.look, "loaded", lambda _: True), (instant.look, "ending", lambda _: {"on": True}),
                (instant.look, "Crash", lambda _: crash), (instant.mission, "alive", lambda _: True),
                (instant.mission, "again", self.second), (instant, "command", lambda how, master: [how]),
                (instant.held, "run", self.held)):
            patch = mock.patch.object(where, name, other)
            patch.start()
            self.addCleanup(patch.stop)

    def second(self, _customers, _master, how):
        self.seconds.append(how)
        return list(self.again[0])

    def held(self, command, names, at, **_):
        """Stands in for held.run: the steps of the first upgrade, and then those of the second."""
        steps, self.kinds = self.kinds[0], self.kinds[1:] or self.kinds
        for number, step in enumerate(steps, 1):
            if at(number, step, {10}):
                return steps[:number], KILLED if self.code is None else self.code
        return steps, 0 if self.code is None else self.code

    def upgrade(self, device, customers=None, how="now"):
        """An Upgrade on an nginx that is not there, with these customers."""
        self.kinds = [STEPS, AGAIN]
        made = Upgrade.__new__(Upgrade)
        made.how, made.device, made.master, made.nginx = how, device, 7, [7, 8]
        made.customers, made.names, made.facts = customers or Customers(), {}, {}
        return made

    def facts(self, note):
        return json.loads(note.rpartition("\n")[2])

    def test_it_is_killed_at_the_step_at_which_the_device_says_so(self):
        device = Device(instant.SAVED_AGAIN, instant.KILLED)
        passed, note = instant.one_kill(self.upgrade(device), "here", 1, 3)
        self.assertTrue(passed)
        self.assertTrue(note.startswith("killed before step 2, write a: nobody cut off\n"), note)
        facts = self.facts(note)
        self.assertEqual((facts["here"]["step"], facts["here"]["name"], facts["here"]["answer"]), (2, "write a", instant.KILLED))
        self.assertEqual(facts["here_steps"]["count"], 2)
        self.assertNotIn("ending", facts)

    def test_after_the_answer_to_go_on_nobody_asks_again(self):
        device = Device(instant.ALONE)
        passed, note = instant.one_kill(self.upgrade(device), "here", 2, 3)
        self.assertEqual((passed, device.asked), (True, ["here"]))
        self.assertTrue(note.startswith("not killed: nobody cut off"))
        self.assertEqual((self.facts(note)["here"]["step"], self.facts(note)["ending"]), (2, {"on": True}))

    def test_only_the_steps_that_were_asked_for_are_saved(self):
        device = Device(*[instant.SAVED_AGAIN] * 9)
        self.upgrade(device).run("here", 2, 2)
        self.assertEqual(len(device.asked), 1)

    def test_an_upgrade_that_ends_otherwise_than_it_was_told_gets_no_verdict(self):
        for answer, self.code in ((instant.KILLED, 0), (instant.KILLED, 1), (instant.ALONE, KILLED), (instant.ALONE, 1)):
            with self.subTest(answer=answer, code=self.code), self.assertRaisesRegex(SystemExit, "but the upgrade ended with"):
                instant.one_kill(self.upgrade(Device(answer)), "here", 1, 3)

    def test_each_thing_that_goes_wrong_fails_it(self):
        for customers, again, words, seconds in (
                (Customers(cut=["4 of 20 old connections cut off"]), [], "4 of 20 old connections cut off", []),
                (Customers(main=["nginx's main process is dead"]), [], "nginx's main process is dead", ["now"]),
                (Customers(), ["the upgrade cannot be run again"], "the upgrade cannot be run again", ["now"])):
            with self.subTest(words):
                self.seconds, self.again = [], (again, [])
                passed, note = instant.one_kill(self.upgrade(Device(instant.KILLED), customers), "here", 1, 3)
                self.assertFalse(passed)
                self.assertIn(f"killed before step 1, open a: {words}\n", note)
                # Who is cut off already says enough: nothing is upgraded again then.
                self.assertEqual(self.seconds, seconds)

    def test_the_second_upgrade_is_the_same_version_and_after_a_planted_fault_the_fixed_one(self):
        for how, then in (("now", "now"), ("before", "before"), ("cut", "now"), ("twice", "now")):
            self.seconds = []
            instant.one_kill(self.upgrade(Device(instant.KILLED), how=how), "here", 1, 3)
            self.assertEqual(self.seconds, [then], how)

    def test_two_kills_are_told_and_judged_together(self):
        passed, note = instant.two_kills(self.upgrade(Device(instant.KILLED, instant.SAVED_AGAIN, instant.KILLED)), 1, 3)
        self.assertTrue(passed)
        self.assertTrue(note.startswith("killed before step 1, open a; the second upgrade killed before step 2, write b: nobody"), note)
        facts = self.facts(note)
        self.assertEqual((facts["first"]["step"], facts["again"]["step"]), (1, 2))

    def test_a_first_kill_that_cuts_customers_off_fails_before_any_second_upgrade(self):
        for customers in (Customers(cut=["cut"]), Customers(main=["cut"])):
            device = Device(instant.KILLED)
            passed, note = instant.two_kills(self.upgrade(device, customers), 1, 3)
            self.assertFalse(passed)
            self.assertTrue(note.startswith("killed before step 1, open a: cut\n"), note)
            self.assertEqual((device.asked, self.seconds), (["first"], []))

    def test_without_a_first_kill_there_is_no_second(self):
        device = Device(instant.ALONE)
        self.assertEqual(instant.two_kills(self.upgrade(device), 1, 3)[1].partition(":")[0], "not killed")
        self.assertEqual(device.asked, ["first"])

    def many(self, step, *answers):
        device = Device(5, *answers)
        with mock.patch.object(instant, "Device", lambda: device), mock.patch.object(instant, "own_randomness") as own, \
                mock.patch.object(instant, "Upgrade", lambda how, device: self.upgrade(device, how=how)):
            _, (passed, note) = instant.many("now", step)
        own.assert_called_once_with(5)
        return device, passed, note

    def test_many_copies_are_all_killed_at_one_step_whatever_the_device_says(self):
        device, passed, note = self.many(2, instant.ALONE)
        self.assertEqual((passed, device.asked), (True, ["place", "copy"]))
        self.assertTrue(note.startswith("killed before step 2, write a: "), note)
        self.assertEqual(self.facts(note)["place"], 5)

    def test_a_copy_that_was_not_killed_at_that_step_gets_no_verdict(self):
        with self.assertRaisesRegex(SystemExit, "not killed at step 9"):
            self.many(9)
        self.code = 1
        with self.assertRaisesRegex(SystemExit, "not killed at step 2: 1"):
            self.many(2, instant.ALONE)

    def main(self, *words, answers=()):
        """Runs the command. Returns the device, and what was printed."""
        device = Device(*answers)
        with mock.patch.object(instant, "Upgrade", lambda how, device: self.upgrade(device, how=how)), \
                mock.patch.object(instant, "Device", lambda: device), contextlib.redirect_stdout(io.StringIO()) as said:
            instant.main(*words)
        return device, said.getvalue()

    def test_many_gets_its_step_and_how_slow_the_reporter_is(self):
        for numbers, got in ((("2",), ("now", 2)), (("2", "1.5"), ("now", 2, 1.5))):
            device, asked = mock.Mock(), []
            with mock.patch.object(instant, "many", lambda *words: asked.append(words) or (device, (False, "why"))):
                instant.main("many", "now", *numbers)
            self.assertEqual(asked, [got])
            device.qpu.verdict.assert_called_once_with(False, "why")

    def test_given_steps_are_killed_without_a_device(self):
        for numbers, words in (("2", "killed before step 2, write a"), ("0", "not killed"),
                               ("1,2", "killed before step 1, open a; the second upgrade killed before step 2, write b"),
                               ("1,0", "killed before step 1, open a; the second upgrade not killed")):
            said = json.loads(self.main("given", "now", numbers)[1])
            self.assertEqual((said["passed"], said["note"]), (True, f"{words}: nobody cut off"))

    def test_what_the_device_hears_is_the_verdict(self):
        for what, answers in (("walk", [instant.KILLED]), ("pairs", [instant.KILLED, instant.KILLED])):
            device, _ = self.main(what, "now", "1", "3", answers=answers)
            ((passed, note),) = device.said
            self.assertTrue(passed)
            self.assertEqual("second upgrade" in note, what == "pairs")


if __name__ == "__main__":
    unittest.main()
