"""What look.py sees of processes and files, from a /proc and a shield folder made here.
Run: python3 -m unittest discover -s demo/instant/tests"""
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import look  # noqa: E402

HELD = "232 0x1 0x2"


class Machine(unittest.TestCase):
    """A folder in the place of / and a clock that goes on only in a sleep."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name).resolve()
        home = self.folder / "home"
        home.mkdir()
        self.sleeps = []
        self.clock = SimpleNamespace(now=0.0, monotonic=lambda: self.clock.now, sleep=self.sleep)
        for name, other in (("Path", lambda name: self.folder / str(name).lstrip("/")), ("HOME", home), ("time", self.clock)):
            patch = mock.patch.object(look, name, other)
            patch.start()
            self.addCleanup(patch.stop)

    def sleep(self, seconds):
        self.clock.now += seconds
        self.sleeps.append(seconds)
        self.then(len(self.sleeps))

    def then(self, _):
        """What the machine does between two looks."""

    def process(self, pid, state="S (sleeping)", held_by=0, doing=HELD, maps="libc.so", more=""):
        """Makes /proc/PID for a process in this state."""
        folder = self.folder / "proc" / str(pid)
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "status").write_text(f"Name:\tnginx\nState:\t{state}\nTracerPid:\t{held_by}\nSigBlk:\t00ff\n{more}no tab here\n")
        (folder / "syscall").write_text(doing + "\n")
        (folder / "maps").write_text(maps)

    def shield(self, name, data):
        """Makes a file in the folder of the shield."""
        path = look.HOME / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    def test_who_holds_a_process_and_what_it_does(self):
        self.process(7, "t (tracing stop)", 9)
        self.assertEqual(look.process(7), {"state": "t", "held_by": 9, "doing": HELD, "blocks": "00ff"})
        self.assertIsNone(look.process(8))

    def test_the_agent_is_there_or_not_or_the_process_has_ended(self):
        self.process(7, maps="/var/lib/qshield/7-1/agent.so")
        self.process(8)
        self.assertEqual([look.loaded(pid) for pid in (7, 8, 9)], [True, False, None])

    def test_it_is_on_when_one_control_file_says_one(self):
        self.assertFalse(look.switched_on())
        self.shield("7-1/a/control", b"QSH1\0\0\0\0")
        self.assertFalse(look.switched_on())
        self.shield("7-1/b/control", b"QSH1\1\0\0\0")
        self.assertTrue(look.switched_on())

    def test_files_are_named_without_the_process_and_told_by_their_contents(self):
        self.shield("7-1/a/control", b"one")
        before = look.files()
        self.assertEqual(before, {"a/control": f"3 {look.short_hash('one')}"})
        self.shield("7-1/a/control", b"two")
        self.assertNotEqual(look.files(), before)

    def test_what_a_verdict_holds_of_it(self):
        self.process(7, "t (tracing stop)", 9, maps="/agent.so")
        self.process(9, held_by=3)
        seen = look.look([7, 8], {9})
        self.assertEqual(look.small(seen), {"nginx": [f"t held by 9: {HELD}", None], "upgrade": ["S held by 3: 232"],
                                            "agent_in": [True, None], "on": False, "files": 0})
        self.assertEqual(look.ending([7, 8])["agent_in"], [True, None])
        self.assertEqual(look.differences(seen, {**seen, "on": True}), ["on"])
        self.assertNotEqual(look.whole(seen), look.whole({**seen, "on": True}))

    def test_it_is_at_rest_when_nobody_runs_and_two_looks_are_equal(self):
        self.process(7, "R (running)")

        def then(number):
            if number == 3:
                self.process(7, doing="61 0x1")
            if number == 4:
                self.process(7)
        self.then = then
        self.assertEqual(look.at_rest([7], [])["nginx"][0]["doing"], HELD)
        self.assertEqual(len(self.sleeps), 5)

    def test_one_that_never_rests_gets_no_state(self):
        self.process(7, "R (running)")
        with self.assertRaisesRegex(SystemExit, "does not come to rest"):
            look.at_rest([], [7])
        self.assertAlmostEqual(self.clock.now, 5, delta=0.1)

    def test_a_crash_that_is_still_written_down_is_seen(self):
        self.process(7, more="CoreDumping:\t1\n")
        self.process(8, more="CoreDumping:\t0\n")
        self.assertEqual([look.dumping(pid) for pid in (7, 8, 9)], [True, False, None])


class Crash(unittest.TestCase):
    """The states of a process, one after the other, as the watcher sees them."""

    def facts(self, *states, last):
        """What is noted of a process that has these states. The last one stays."""
        left, seen = list(states), look.threading.Event()

        def dumping(_):
            if not left:
                seen.set()
                return last
            return left.pop(0)
        with mock.patch.object(look, "dumping", dumping):
            crash = look.Crash(7)
            self.assertTrue(seen.wait(30))
            found = crash.facts()
            self.assertFalse(crash._thread.is_alive())
        return found

    def test_one_that_lives_has_no_crash(self):
        found = self.facts(False, False, last=False)
        self.assertEqual((found["hidden"], found["seen"], found["gone"]), (False, None, None))

    def test_one_that_crashed_and_is_gone_is_not_hidden(self):
        found = self.facts(False, True, last=None)
        self.assertFalse(found["hidden"])
        self.assertLessEqual(found["seen"], found["gone"])

    def test_one_that_still_looks_alive_is_hidden_and_its_end_is_waited_for(self):
        with mock.patch.object(look.threading.Thread, "join", autospec=True) as waited:
            crash = look.Crash.__new__(look.Crash)
            crash._pid, crash._began, crash.seen, crash.gone = 7, 0, 1, None
            crash._over, crash._thread = look.threading.Event(), look.threading.Thread()
            waited.side_effect = lambda *_: setattr(crash, "gone", 2)
            with mock.patch.object(look, "dumping", lambda _: True):
                found = crash.facts()
        self.assertEqual((found["hidden"], found["gone"], waited.call_args_list[0].args[1:]), (True, 2, (20,)))


if __name__ == "__main__":
    unittest.main()
