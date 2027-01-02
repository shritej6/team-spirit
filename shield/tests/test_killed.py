"""The upgrade is killed at each of its steps, on a real nginx without Virtax.
Needs root: run scripts/test-shield.sh. demo/upgrade does the same in Virtax.

demo/upgrade/mission.py does the work. It first counts the steps of an upgrade:
the moments at which a kill can make a difference. A future is one more upgrade
on a fresh nginx, killed just before one of these steps."""
import json
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import linux
from bench import HOME, SHIELD, Load, Nginx

MISSION = SHIELD.parent / "demo/upgrade/mission.py"
sys.path.insert(0, str(MISSION.parent))
import steps  # noqa: E402


# A shell command that puts an empty folder over HOME, for this process only.
ALONE = 'mkdir -p "$0" && mount -t tmpfs tmpfs "$0" && exec "$@"'


def mission(*words):
    """Runs mission.py, and returns what it prints."""
    done = subprocess.run([sys.executable, MISSION, *map(str, words)], capture_output=True, text=True)
    if done.returncode:
        raise AssertionError(done.stderr)
    return done.stdout


def one(what, file, load="", *more):
    """One fresh nginx and one upgrade of it. Prints what the mission says."""
    server = Nginx()
    try:
        under = Load(server, old=20, churn=1) if load else None
        said = mission(what, server.home / "pid", file, *more)
        lost = under.stop()["errors"] if under else []
        if what == "given":
            passed, note = json.loads(said)
            print(json.dumps([passed and not lost, note, lost]))
    finally:
        server.close()


def apart(*words):
    """Runs `one` where no other server's files are seen: each run must take
    the same steps, and an upgrade also removes what ended servers left."""
    done = subprocess.run(["unshare", "--mount", "sh", "-c", ALONE, HOME, sys.executable, __file__,
                           "one", *map(str, words)], capture_output=True, text=True)
    if done.returncode:
        raise AssertionError(done.stderr)
    return done.stdout


class Steps(unittest.TestCase):
    def test_a_signal_during_our_call_is_no_step(self):
        """It comes by chance, so it must not change the row of steps."""
        namer = steps.Namer({7: "master"})
        let_run, heard = (steps.PTRACE, [steps.CONT, 7, 0, 0]), (steps.WAIT, [7, 0, 0, 0])
        row = [namer.step(1, *call) for call in (let_run, heard, let_run, heard, heard)]
        self.assertEqual([step for step in row if step], ["let run master", "master runs our call"])


@linux.only
class Killed(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.file = Path(folder.name) / "steps"

    def steps(self, *cut):
        """The names of the steps of one whole upgrade, in order."""
        apart("count", self.file, "", *cut)
        return json.loads(self.file.read_text())

    def futures(self, load, *each):
        """[passed, note, errors under load] of each (step to kill at, more words)."""
        with ThreadPoolExecutor(4) as pool:
            return list(pool.map(lambda words: json.loads(apart("given", self.file, load, *words)), each))

    def test_no_step_cuts_a_customer_off(self):
        steps = self.steps()
        for who in ("master", "worker 1", "worker 2"):
            self.assertIn(f"{who} runs our call", steps)
        self.assertIn("the switch is set", steps)
        got = self.futures("", *([number] for number in range(len(steps) + 1)))
        print(f"\nkilled at each of {len(steps)} steps, or not at all")
        self.assertEqual([future for future in got if not future[0]], [])

    def test_killed_while_nginx_runs_our_call(self):
        """Later and later in the few milliseconds that the call takes, under load."""
        steps = self.steps()
        got = self.futures("load", *([steps.index(f"{who} runs our call") + 1, "now", late / 2000]
                                     for who in ("master", "worker 1") for late in range(10)))
        self.assertEqual([future for future in got if not future[0]], [])

    def test_an_upgrade_that_cuts_connections_fails(self):
        """The planted fault: only the futures after the cut may fail."""
        steps = self.steps("cut")
        cut, every = steps.index("signal 9 to worker 1") + 1, range(len(steps) + 1)
        got = self.futures("", *([number, "cut"] for number in every))
        self.assertEqual([passed for passed, *_ in got], [0 < number <= cut for number in every], got)
        self.assertIn("old connections cut off", got[0][1])


if __name__ == "__main__":
    one(*sys.argv[2:])
