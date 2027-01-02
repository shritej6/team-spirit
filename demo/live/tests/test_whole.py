"""The whole rehearsal, with machines that are not there: what reaches the live machine,
and when. Run: python3 -m unittest discover -s demo/live/tests

The stand-in has the files that demo/live/guest.py would write, and a shield whose
`apply` changes the live machine. Nothing else decides here but live.py and rules.py."""
import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import lab  # noqa: E402
import live  # noqa: E402

STEPS = ["open x", "write x"]
NEW = "X25519MLKEM768"


def server(kernel):
    """A look at a server that nobody has upgraded."""
    return {"kernel": kernel, "processes": [{"process": 7, "started": "9"}], "disk": "bb", "old_files": [],
            "shield_files": [], "key_exchange": "X25519"}


class Machine:
    """One machine. `world` is the whole stand-in."""

    def __init__(self, world, name, state):
        self.world, self.name, self.state, self.files = world, name, state, {}
        self.looks = 0

    def wait_for(self, name):
        if name == "counted":
            return self.world.counted
        return None if (self.name, name) in self.world.silent else {}

    def put(self, name, text):
        self.files.setdefault(name, []).append(text)

    def ask(self, what):
        return self.world.door if what == "door" else json.loads(json.dumps(self.state))

    def must(self, *words):
        self.world.said.append((self.name, " ".join(words)))
        if "reload" in words[-1]:
            self.state["processes"] = [{"process": 7, "started": "9"}, {"process": 8, "started": "10"}]

    def read(self, name):
        if name == "outside":
            return {"seen": {"saved": {"answers": {"good": 5}}}}
        self.looks += 1                   # its customers end a moment after they are told to
        return {"old": self.world.old, "new": {"good": 1}, "finished": "finish" in self.files and self.looks > 1}

    def run(self, *words):
        """The shield, as a person calls it."""
        command = words[-1].split("shield.py ")[1].split()[0]
        self.world.shield.append((self.name, command))
        if command == "apply":
            self.state["key_exchange"] = self.world.exchange
        return SimpleNamespace(stdout=self.world.reply or json.dumps({"state": "new" if command == "apply" else "old"}), stderr="why")

    def log(self):
        return "its log"


class World:
    """Stands for lab.Lab, lab.explore and the clock. Its values say what goes wrong: `failing`
    futures, `silent` machines, a `door` that is closed, or copies that are `open`."""

    def __init__(self, folder):
        self.folder, self.machines, self.said, self.shield = folder, [], [], []
        self.counted = {"steps": STEPS, "code": 0, "reply": [], "wrong": []}
        self.door, self.old, self.reply, self.silent = True, {"good": 9}, None, set()
        self.exchange = NEW
        self.failing, self.checker, self.open, self.closed = {}, {"ok": True, "U": "0"}, False, 0

    def machine(self, name, state):
        self.machines.append(Machine(self, name, state))
        return self.machines[-1]

    def network(self):
        return "a net"

    def start(self, disk, command, net=None):
        name = {"sh": "outside"}.get(command[0]) if "sleep 7200" in command[-1] else "live" if net else "fresh"
        return self.machine(name, server("a live kernel" if name == "live" else "a fresh kernel"))

    def save(self, machine):
        return SimpleNamespace(of=machine.name, state=machine.ask("look"))

    def disk_of(self, point):
        return "the disk of the save"

    def copy(self, point, has_net):
        return self.machine(f"copy of {point.of}", point.state)

    def remove(self, machine):
        self.machines.remove(machine)

    def stopped(self):
        return []

    def close(self):
        self.closed += 1

    def explore(self, root, folder, name, shares):
        """The engine: one future for each share. It gives the root's own look back."""
        self.shares = shares
        rows = [{"parent": None, "answer": None, "state": "running", "note": None}]
        for number in range(len(shares)):
            words = self.failing.get((name.rpartition("-")[2], number))
            facts = {"future": number, "closed": not self.open, "look": root.state}
            rows.append({"parent": "root", "answer": str(number), "state": "failed" if words else "passed",
                         "note": f"{words or 'nobody cut off'}\n{json.dumps(facts)}"})
        (folder / f"{name}.worlds").write_text("".join(json.dumps(row) + "\n" for row in rows))
        return self.checker


class Whole(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.world = World(self.folder)
        ticks = iter(range(10 ** 6))
        clock = SimpleNamespace(monotonic=lambda: next(ticks), sleep=lambda _: None)
        for name, other in (("Lab", lambda: self.world), ("explore", self.world.explore),
                            ("address_of", lambda name: f"address of {name}"), ("time", clock)):
            patch = mock.patch.object(live, name, other)
            patch.start()
            self.addCleanup(patch.stop)

    def run_it(self, *more):
        """(exit code, what was reported)"""
        words = ["live.py", "just-started", str(self.folder), "--disk", "d", *more]
        with mock.patch.object(sys, "argv", words), contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()):
            code = live.main()
        (file,) = self.folder.glob("*.json")
        self.assertEqual(self.world.closed, 1, "what was made must be removed, however it ends")
        return code, json.loads(file.read_text())

    def applied(self):
        """The machines on which the upgrade was applied."""
        return [name for name, command in self.world.shield if command == "apply"]

    def test_when_every_copy_passes_the_live_machine_is_upgraded_once(self):
        code, said = self.run_it()
        self.assertEqual((code, self.applied()), (0, ["live"]))
        self.assertEqual((said["live"]["why_not"], said["live"]["upgraded"], said["live"]["untouched"]), ([], True, False))
        self.assertTrue(said["live"]["processes_kept"])
        self.assertEqual(said["outcomes"], {"copy of the live machine": "passed", "fresh start from its disk": "passed"})
        self.assertTrue(said["same"])
        self.assertEqual(self.world.shares, ["1/3"] * 3)  # a kill before each step, and none
        (outside,) = [one for one in self.world.machines if one.name == "outside"]
        self.assertEqual(outside.files["now"][-3:], ["after the copies", "upgraded", "at the end"])

    def test_customers_that_never_finish_give_no_result(self):
        with mock.patch.object(Machine, "read", lambda *_: {"finished": False}):
            code, said = self.run_it()
        self.assertEqual(code, 1)
        self.assertIn("the customers did not finish: its log", said["error"])

    def test_it_is_upgraded_only_when_the_shield_says_so_and_customers_get_it(self):
        for change in ({"exchange": "X25519"}, {"reply": '{"state": "half"}'}):
            with self.subTest(change):
                self.world.__init__(self.folder)
                vars(self.world).update(change)
                said = self.run_it()[1]["live"]
                self.assertEqual((said["applied"] is None, said["upgraded"]), (False, False))

    def refused(self, *more):
        """The live machine was not touched. The report."""
        code, said = self.run_it(*more)
        self.assertEqual((code, self.applied()), (0, []))
        self.assertEqual((said["live"]["applied"], said["live"]["upgraded"]), (None, False))
        self.assertTrue(said["live"]["why_not"])
        return said

    def test_one_copy_that_fails_keeps_the_upgrade_from_the_live_machine(self):
        self.world.failing = {("live", 2): "killed before step 2: 4 of 20 old connections cut off"}
        said = self.refused()
        self.assertTrue(said["live"]["untouched"])
        self.assertEqual(said["outcomes"], {"copy of the live machine": "customers cut off", "fresh start from its disk": "passed"})
        self.assertFalse(said["same"])

    def test_a_copy_that_reached_the_outside_keeps_it_away_too(self):
        self.world.open = True
        self.assertIn("a copy could reach the machine outside", self.refused()["live"]["why_not"])

    def test_so_does_a_checker_that_does_not_agree(self):
        self.world.checker = {"ok": False}
        said = self.refused()
        self.assertEqual(said["outcomes"]["copy of the live machine"], "no result")

    def test_so_does_an_upgrade_that_does_not_finish_on_a_copy(self):
        self.world.counted = {**self.world.counted, "code": 1, "reply": ["libc"]}
        self.assertIn("does not finish on a copy: libc", self.refused()["live"]["why_not"][0])

    def test_so_does_a_live_machine_that_changed_after_its_save(self):
        said = self.refused("--then", "reload")
        self.assertIn("processes", said["live"]["why_not"][0])
        self.assertFalse(said["live"]["untouched"])
        self.assertNotIn("fresh", said)

    def test_the_planted_bad_upgrade_is_not_tried_on_a_fresh_start(self):
        self.assertNotIn("fresh", self.run_it("--how", "cut")[1])

    def test_a_customer_who_lost_something_is_told(self):
        self.world.old = {"good": 8, "cut off": 1}
        self.assertEqual(self.run_it()[1]["live"]["customers_wrong"], ["old connections: 1 times cut off"])

    def test_what_gives_no_result_is_an_error_and_never_a_verdict(self):
        for change, words in (({"door": False}, "does not reach the one outside"), ({"counted": None}, "the steps were not counted"),
                              ({"silent": {("live", "ready")}}, "not in its state: its log"),
                              ({"silent": {("outside", "outside")}}, "no customers outside"),
                              ({"reply": "no words of JSON"}, "the shield gave no answer: why")):
            with self.subTest(words):
                self.world.__init__(self.folder)
                vars(self.world).update(change)
                code, said = self.run_it()
                self.assertEqual((code, self.applied()), (1, []))
                self.assertIn(words, said["error"])
                self.assertNotIn("outcomes", said)

    def test_a_fresh_start_that_never_comes_up_is_told(self):
        self.world.silent = {("fresh", "ready")}
        said = self.run_it()[1]
        self.assertEqual(said["outcomes"]["fresh start from its disk"], "nginx does not start")
        self.assertFalse(said["same"])


class Engine(unittest.TestCase):
    """`explore` starts the engine's script, and reads what the checker said."""

    def explore(self, code, checked):
        with tempfile.TemporaryDirectory() as folder:
            if checked is not None:
                (Path(folder) / "x.checked").write_text(checked)
            done = SimpleNamespace(returncode=code, stderr="no room")
            with mock.patch.object(lab.subprocess, "run", return_value=done):
                return lab.explore(SimpleNamespace(name="m"), Path(folder), "x", ["1/2", "1/2"])

    def test_a_checker_that_said_no_is_heard_and_an_engine_without_one_is_an_error(self):
        self.assertEqual(self.explore(0, '{"ok": true}'), {"ok": True})
        self.assertEqual(self.explore(1, '{"ok": false}'), {"ok": False})
        self.assertEqual(self.explore(1, ""), {})
        with self.assertRaisesRegex(lab.Failed, "no room"):
            self.explore(1, None)


if __name__ == "__main__":
    unittest.main()
