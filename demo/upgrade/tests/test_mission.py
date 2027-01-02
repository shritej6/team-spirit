"""How one future of the nginx upgrade gets its verdict. nginx, its customers and
the upgrade are stand-ins here: only what the verdict is made of is tested.
Run: python3 -m unittest discover -s demo/upgrade/tests"""
import contextlib
import io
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

    def test_a_quantum_safe_customer_who_is_not_served_fails_it(self):
        with nginx(Customers()), mock.patch.object(mission, "as_new_client", side_effect=mission.NoAnswer("no hello")):
            self.assertEqual(mission.again(Customers(), 1, "now"), ["a quantum-safe customer was not served: no hello"])

    def test_the_bad_upgrade_is_followed_by_the_good_one(self):
        for how, second in (("cut", "now"), ("before", "before"), ("now", "now")):
            with nginx(Customers()) as again:
                self.assertEqual(mission.again(Customers(), 1, how), [])
            self.assertEqual(again.call_args.args[0], mission.command(second, 1))


class Connection:
    """A customer whose server answers `came`; `port` is its own."""

    def __init__(self, came=PAGE, port=5):
        self.came, self.socket = came, mock.MagicMock()
        self.socket.getsockname.return_value = ("host", port)

    def fetch(self):
        if isinstance(self.came, Exception):
            raise self.came
        return self.came


class Asked(unittest.TestCase):
    """What one customer sees."""

    def test_an_answer_over_the_same_connection_is_good_and_nothing_else_is(self):
        for client, seen in ((Connection(), mission.GOOD), (Connection(port=6), mission.AGAIN), (Connection(b"x"), mission.WRONG_PAGE),
                             (Connection(ConnectionResetError()), mission.CUT), (Connection(mission.NoAnswer()), mission.CUT)):
            self.assertEqual(mission.ask(client, PAGE, 5), seen)
        self.assertEqual(mission.ask(Connection(port=6), PAGE), mission.GOOD)     # a new one has no port from before

    def test_a_new_customer_who_cannot_connect_is_cut_off(self):
        with mock.patch.object(mission, "Client", side_effect=ConnectionRefusedError):
            self.assertEqual(mission.ask_new("address", PAGE), mission.CUT)
        with mock.patch.object(mission, "Client", return_value=Connection()):
            self.assertEqual(mission.ask_new("address", PAGE), mission.GOOD)


class Alive(unittest.TestCase):
    def test_a_process_is_alive_until_it_is_gone_or_over(self):
        for said, alive in (("State:\tS (sleeping)\nVmSize:\t9 kB\n", True), ("State:\tZ (zombie)\nVmSize:\t9 kB\n", False), (FileNotFoundError(), False),
                            (ProcessLookupError(), False)):
            status = mock.Mock(side_effect=said) if isinstance(said, Exception) else mock.Mock(return_value=said)
            with mock.patch.object(mission, "Path", return_value=mock.Mock(read_text=status)):
                self.assertEqual(mission.alive(7), alive, said)


class Held(unittest.TestCase):
    """Connections are held until every worker process has enough of them."""

    def held(self, turns):
        """`turns`: which worker gets each connection, over and over."""
        given, has = [], {8: {"socket:[1]"}, 9: {"socket:[2]"}}

        def connect(_):
            worker = turns[len(given) % len(turns)]
            given.append(worker)
            if worker:
                has[worker].add(f"socket:[{10 + len(given)}]")
            return Connection(port=100 + len(given))
        server = mock.Mock(master=7, processes=lambda: [7, 8, 9])
        with mock.patch.object(mission.shield, "tls_ports", return_value=([("host", 443)], [])), \
                mock.patch.object(mission, "Client", return_value=Connection()), \
                mock.patch.object(mission, "sockets", lambda pid: set(has[pid])):
            return mission.Customers(server, connect), given

    def test_every_worker_has_its_share(self):
        customers, given = self.held([8, 8, 9])
        self.assertEqual(min(given.count(8), given.count(9)), mission.EACH)
        self.assertEqual(given[-1], 9)                       # and no more than needed
        self.assertEqual((customers.address, customers.page, customers.served), (("host", 443), PAGE, 0))
        self.assertEqual(customers.ports, [101 + number for number in range(len(given))])
        customers.ask_before()
        self.assertEqual(customers.before, {mission.GOOD: len(given)})

    def test_a_worker_that_gets_none_ends_it(self):
        with self.assertRaisesRegex(SystemExit, "does not share"):
            self.held([8])

    def test_a_customer_without_an_answer_before_the_upgrade_ends_it(self):
        customers, _ = self.held([8, 9])
        customers.old[3].came = b"another"
        with self.assertRaisesRegex(SystemExit, "did not answer before"):
            customers.ask_before()

    def test_the_sockets_of_a_process_are_told_from_its_files(self):
        with tempfile.TemporaryDirectory() as folder:
            for number, name in enumerate(("socket:[5]", "/var/log/x", "pipe:[6]")):
                (Path(folder) / str(number)).symlink_to(name)
            with mock.patch.object(mission, "Path", lambda _: Path(folder)):
                self.assertEqual(mission.sockets(8), {"socket:[5]"})


class Words(unittest.TestCase):
    def test_each_kind_of_upgrade_has_its_own_program(self):
        for how, build in (("now", "build"), ("before", "build-before")):
            self.assertEqual(mission.command(how, 7)[2:], [str(mission.SHIELD / "shield.py"), "apply", "--pid", "7",
                                                           "--build", str(mission.SHIELD / build)])
        self.assertEqual(mission.command("cut", 7)[2:], [str(HERE / "cut.py"), "apply", "--pid", "7"])
        with self.assertRaises(KeyError):
            mission.command("another", 7)


class Command(unittest.TestCase):
    """What the machine runs: which step is killed, and what the device hears."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.pid, self.file = Path(folder.name) / "pid", Path(folder.name) / "steps.json"
        self.pid.write_text("7\n")
        self.file.write_text(json.dumps(KNOWN))
        self.device = mock.Mock()
        self.device.draw.return_value = (2,)

    def main(self, what, *words, customers=None, ended=(KNOWN[:2], KILLED)):
        customers = customers or Customers()
        customers.ask_before = mock.Mock()
        server = mock.Mock(processes=lambda: [7, 8])
        with nginx(customers), mock.patch.object(mission, "Server", return_value=server), \
                mock.patch.object(mission, "Customers", return_value=customers), \
                mock.patch.object(mission.steps, "run", return_value=ended) as self.ran, \
                mock.patch.dict(sys.modules, qpu=mock.Mock(Qpu=lambda: self.device)), \
                contextlib.redirect_stdout(io.StringIO()) as said:
            mission.main(what, self.pid, self.file, *words)
        return said.getvalue()

    def test_the_device_chooses_the_step_and_hears_the_verdict(self):
        for customers, good in ((Customers(), True), (Customers(new="cut off"), False)):
            self.main("walk", customers=customers)
            self.assertEqual(self.ran.call_args.args[2:], (2, 0))      # at once, and not later
            self.assertIs(self.device.verdict.call_args.args[0], good)
            self.assertIn("killed before step 2, write a", self.device.verdict.call_args.args[1])
        self.device.draw.assert_called_with("kill")

    def test_a_given_step_can_be_held_first(self):
        self.assertTrue(json.loads(self.main("given", "2", "now", "1.5"))[0])
        self.assertEqual(self.ran.call_args.args[2:], (2, 1.5))
        self.device.draw.assert_not_called()

    def test_steps_are_counted_only_in_an_upgrade_that_ended_well(self):
        self.main("count", ended=(["a", "b"], 0))
        self.assertEqual(json.loads(self.file.read_text()), ["a", "b"])
        with self.assertRaisesRegex(SystemExit, "ended with 1"):
            self.main("count", ended=(["a"], 1))
        self.assertEqual(json.loads(self.file.read_text()), ["a", "b"])

class Model(unittest.TestCase):
    def test_every_kill_and_the_undisturbed_upgrade_have_the_same_share(self):
        with tempfile.TemporaryDirectory() as folder:
            steps = Path(folder) / "steps.json"
            steps.write_text(json.dumps(KNOWN))
            out = subprocess.run([sys.executable, HERE / "model.py", steps], capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(out.stdout), {"kill": {"one_of": ["1/4"] * 4}})


if __name__ == "__main__":
    unittest.main()
