"""How one future of the nginx upgrade gets its verdict. nginx, its customers and
the upgrade are stand-ins here: only what the verdict is made of is tested."""
import contextlib
import json
import signal
import subprocess
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import mission  # noqa: E402

KNOWN = ["open a", "write a", "rename a"]
KILLED = -signal.SIGKILL
PAGE = b"page"


class Customers(mission.Customers):
    """Two old connections and a main process, as told."""

    def __init__(self, old=("good", "good"), new="good", main=True):
        self.address, self.master, self.page = ("host", 443), 1, PAGE
        self.old, self.ports, self.served = [1, 2], [1, 2], 0
        self.before, self.after, self.newly = Counter(), Counter(), Counter()
        self.told, self.new, self.main = Counter(old), new, main

    def _ask_old(self):
        return self.told


@contextlib.contextmanager
def nginx(customers, groups=(mission.NEW,), page=PAGE, second=0):
    """What the verdict asks of the machine. `groups` is what new customers are given,
    one after the other, and `second` how the second upgrade ends."""
    given = [groups[number % len(groups)] for number in range(mission.NEW_CUSTOMERS)]
    done = subprocess.CompletedProcess([], second, "", "it says why")
    with mock.patch.multiple(
            mission, alive=lambda _: customers.main, ask_new=lambda *_: customers.new, Server=mock.Mock(),
            chosen=mock.Mock(side_effect=given), as_new_client=lambda *_: page), \
            mock.patch.object(mission.subprocess, "run", return_value=done) as again:
        yield again


class Future(unittest.TestCase):
    def verdict(self, number=2, done=None, code=None, customers=None, **more):
        customers = customers or Customers()
        done = KNOWN[:number or None] if done is None else done
        code = (KILLED if number else 0) if code is None else code
        with nginx(customers, **more), mock.patch.object(mission, "upgrade", return_value=(done, code)):
            return mission.future(customers, 1, KNOWN, number, "now")

    def test_when_nobody_is_cut_off_it_passes(self):
        for number in (0, 1, 2, 3):
            passed, note = self.verdict(number)
            self.assertTrue(passed, note)
            self.assertIn("nobody cut off", note)

    def test_a_future_that_took_other_steps_gets_no_verdict(self):
        for wrong in ({"done": ["open a", "write b"]}, {"done": ["open a"]}, {"code": 0}, {"code": 1},
                      {"number": 0, "code": KILLED}, {"number": 0, "done": KNOWN[:2]}):
            with self.subTest(wrong), self.assertRaisesRegex(SystemExit, "other steps, or ended with"):
                self.verdict(**wrong)

    def test_each_thing_that_goes_wrong_for_a_customer_fails_it(self):
        for customers, words in ((Customers(old=("good", "cut off")), "1 of 2 old connections cut off"),
                                 (Customers(old=("good", "connected again")), "1 of 2 old customers had to connect again"),
                                 (Customers(old=("wrong page", "good")), "1 of 2 old connections got a wrong page"),
                                 (Customers(new="cut off"), "8 of 8 new customers not served"),
                                 (Customers(new="wrong page"), "8 of 8 new customers got a wrong page"),
                                 (Customers(main=False), "main process is dead, and its workers still serve pages")):
            with self.subTest(words):
                passed, note = self.verdict(customers=customers)
                self.assertFalse(passed)
                self.assertIn(words, note)

    def test_each_thing_that_goes_wrong_after_a_second_upgrade_fails_it(self):
        for more, words in (({"groups": ("old",)}, "still not quantum-safe"),
                            ({"groups": (mission.NEW, "old")}, "still not quantum-safe"),  # one worker of two
                            ({"page": b"another"}, "got a wrong answer"),
                            ({"second": 1}, "cannot be run again: it says why")):
            with self.subTest(words):
                passed, note = self.verdict(**more)
                self.assertFalse(passed)
                self.assertIn(words, note)

    def test_a_second_upgrade_that_does_not_end_fails_it(self):
        with nginx(Customers()) as again:
            again.side_effect = subprocess.TimeoutExpired("upgrade", mission.PATIENCE)
            (wrong,) = mission.again(Customers(), 1, "now")
        self.assertIn("does not end", wrong)
        self.assertEqual(again.call_args.kwargs["timeout"], mission.PATIENCE)


class Model(unittest.TestCase):
    def test_every_kill_and_the_undisturbed_upgrade_have_the_same_share(self):
        with tempfile.TemporaryDirectory() as folder:
            steps = Path(folder) / "steps.json"
            steps.write_text(json.dumps(KNOWN))
            out = subprocess.run([sys.executable, HERE / "model.py", steps], capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(out.stdout), {"kill": {"one_of": ["1/4"] * 4}})


if __name__ == "__main__":
    unittest.main()
