"""The stepper, with the kernel played by a list of what waitpid would give.
Run: python3 -m unittest discover -s demo/instant/tests"""
import signal
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import held  # noqa: E402

STEP, OTHER = (signal.SIGTRAP | 0x80) << 8 | 0x7F, signal.SIGSTOP << 8 | 0x7F


class Held(unittest.TestCase):
    def steps(self, *came, kill_at=None):
        """Runs held.py on `came`: (process, its status, the step it enters). Keeps what was
        asked, killed and resumed."""
        self.asked, self.killed, self.resumed = [], [], []
        left, now = list(came), []

        def waitpid(_, how):
            self.assertEqual(how, 0x40000000)            # also threads and clones
            now[:] = left.pop(0)
            return now[0], now[1]

        def at(number, step, processes):
            self.asked.append((number, step, sorted(processes)))
            return number == kill_at
        child = SimpleNamespace(pid=7, returncode=None)
        with mock.patch.multiple(held.os, waitpid=waitpid, kill=lambda *words: self.killed.append(words)), \
                mock.patch.multiple(held.steps, _start=lambda _: child, _entered=lambda pid: now[2] and (now[2],),
                                    _resume=lambda pid, _: self.resumed.append(pid),
                                    Namer=lambda _: SimpleNamespace(step=lambda pid, name: name)):
            return held.run(["x"], {}, at)

    def test_each_step_is_asked_about_with_the_processes_of_then(self):
        done = self.steps((7, STEP, "a"), (8, OTHER, None), (7, STEP, None), (8, STEP, "b"), (8, 0, None), (7, STEP, "c"), (7, 3 << 8, None))
        self.assertEqual(done, (["a", "b", "c"], 3))
        self.assertEqual(self.asked, [(1, "a", [7]), (2, "b", [7, 8]), (3, "c", [7])])
        self.assertEqual((self.killed, self.resumed), ([], [7, 8, 7, 8, 7]))

    def test_at_a_kill_all_of_them_die_and_nothing_is_asked_any_more(self):
        killed = signal.SIGKILL
        done = self.steps((7, OTHER, None), (8, OTHER, None), (7, STEP, "a"), (8, STEP, "b"), (7, killed, None), (8, killed, None), kill_at=1)
        self.assertEqual(done, (["a", "b"], -killed))
        self.assertEqual(self.asked, [(1, "a", [7, 8])])
        self.assertEqual(sorted(self.killed), [(7, killed), (8, killed)])
        self.assertEqual(self.resumed, [7, 8, 8])        # the one at the step is not resumed


if __name__ == "__main__":
    unittest.main()
