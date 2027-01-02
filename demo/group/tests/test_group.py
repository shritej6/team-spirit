"""Copies of a group on the simulated cluster, whole and with something broken.
Run: python3 -m unittest discover -s demo/group/tests"""

import contextlib
import gzip
import io
import json
import os
import random
import shutil
import signal
import subprocess
import sys
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve()
sys.path[:0] = [str(HERE.parents[3]), str(HERE.parents[1])]
from engine.tests import test_explore  # noqa: E402
import summary  # noqa: E402
from group import KINDS, count, judge, unpack  # noqa: E402

NOTHING = {"machine": [], "point": [], "disk": []}


class Group(test_explore.Run):
    """A run of left, right and coin. Its `vx` is ours, before the simulated one."""

    def __init__(self, cuts, **trouble):
        self.vx = str(HERE.with_name("fake.py"))
        super().__init__("left", "right", f"coin:{cuts}")
        self.vx = str(HERE.parents[1] / "vx.py")
        self.environment |= {"GROUP_VX": str(HERE.with_name("fake.py")),
                             "GROUP_CALLS": str(self.folder / "calls"), **trouble}
        (self.folder / "models").write_text(json.dumps({"cut": {"one_of": ["1/3"] * 3}}))

    def _vx(self, *words):
        return subprocess.run([self.vx, *words], env=self.environment, check=True,
                              capture_output=True, text=True).stdout

    def engine(self, *more):
        machines = [word for machine in self.machines for word in ("--machine", machine)]
        return subprocess.Popen(
            [sys.executable, "-m", self.module, "explore", "--ledger", str(self.ledger), *machines,
             "--models", str(self.folder / "models"), "--socket", str(self.folder / "s"),
             "--vx", self.vx, "--parallel", "3", *more],
            cwd=test_explore.ROOT, env=self.environment, text=True,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE)

    def calls(self):
        return [json.loads(line) for line in (self.folder / "calls").read_text().splitlines()]

    def notes(self):
        """The counts of each world with a verdict."""
        return [json.loads(world["note"].splitlines()[0]) for world in self.worlds().values()
                if world["state"] in ("passed", "failed")]


class Counting(unittest.TestCase):
    """The count itself, by hand-made logs."""

    def test_each_kind_of_fault_is_counted(self):
        sent = [[0, 10], [1, 20], [2, 30]]
        for got, kind in (([[0, 10], [1, 20], [2, 30]], None), ([[0, 10], [2, 30]], "lost"),
                          ([[0, 10], [1, 20], [1, 20], [2, 30]], "doubled"),
                          ([[1, 20], [0, 10], [2, 30]], "reordered"),
                          ([[0, 10], [1, 20], [2, 30], [3, 40]], "impossible")):
            with self.subTest(kind):
                self.assertEqual([name for name, found in count(sent, got).items() if found],
                                 [kind] if kind else [])

    def test_a_message_made_again_after_a_copy_is_told_from_the_first(self):
        found = count([[0, 10], [1, 99]], [[0, 10], [1, 20], [1, 99]])
        self.assertEqual((found["impossible"], found["doubled"], found["lost"]), (1, 1, 0))

    def test_the_logs_are_in_the_note(self):
        left, right = {"sent": [[0, 1]], "got": []}, {"sent": [], "got": [[0, 1]]}
        passed, note = judge(left, right)
        self.assertTrue(passed)
        self.assertEqual(unpack(note.splitlines()[1]), [[[0, 1]], [], [], [[0, 1]]])


class Summary(unittest.TestCase):
    """What summary.py says of a run, and of runs that are broken on purpose."""

    def summarise(self, module, expected, **trouble):
        run = Group(1, **trouble)
        self.addCleanup(run.close)
        run.module = module
        (run.folder / "models").write_text(json.dumps({"cut": {"one_of": ["1/4"] * 4}}))
        run.finish("--world-seconds", "6")
        (run.folder / "x.worlds").write_text("".join(json.dumps(world) + "\n" for world in run.worlds().values()))
        shutil.copy(run.ledger, run.folder / "x.db")
        shutil.copy(run.folder / "calls", run.folder / "x.calls")
        with contextlib.redirect_stdout(io.StringIO()) as said:
            code = summary.main(run.folder, "x", expected)
        (save,) = map(json.loads, (run.folder / "x.copies").read_text().splitlines())
        return code, json.loads(said.getvalue()), save

    def test_every_save_is_described(self):
        code, totals, save = self.summarise("engine", "clean", GROUP_APART="0.1")
        self.assertEqual(code, 0, totals)
        self.assertEqual((save["copies"], save["began_equal"], len(set(save["machines"]))), (3, True, 3))
        self.assertGreaterEqual(save["apart_ms"], 200)
        self.assertGreater(totals["under_way_at_the_saves"], 0)

    def test_faults_are_never_taken_for_clean(self):
        for _ in range(5):  # whether a message is under way at a save is chance
            code, totals, _ = self.summarise("engine.tests.unfrozen", "clean", GROUP_APART="0.2")
            self.assertEqual(code, 1)
            if totals["worlds_with_a_fault"]:
                return
        self.fail(f"a broken engine looks right: {totals}")

    def test_a_point_that_no_call_made_has_no_time(self):
        call = {"call": "capture", "made": "p1", "of": "m1", "began": 1.0, "ended": 1.5}
        self.assertEqual(summary.times(["p1"], [call])["saves_ms"], [[0, 500]])
        for calls in ([call], [call, {**call, "made": "p2", "call": "copy"}]):
            self.assertEqual(set(summary.times(["p1", "p2"], calls).values()), {None})

    def test_copies_that_began_apart_are_not_equal(self):
        past = [[0, 1], [1, 2]]
        copy = [past, past, past, past]
        later = [[*log, [2, 30]] for log in copy]
        other = [[*log, [2, 31]] for log in copy]
        self.assertTrue(summary.began_equal([copy, later, other], [[], []]))
        self.assertFalse(summary.began_equal([later, later, other], [[], []]))
        self.assertFalse(summary.began_equal([copy, later, other], [[[9, 9]], []]))
        self.assertIsNone(summary.began_equal([copy, later], [[], []]))

    def test_the_published_totals_come_out_again_from_the_published_logs(self):
        results = Path(__file__).resolve().parents[3] / "results"
        runs = {}
        for name, lines in (("copies", (results / "group-copies.jsonl").read_bytes()),
                            ("logs", gzip.decompress((results / "group-logs.jsonl.gz").read_bytes()))):
            for line in map(json.loads, lines.splitlines()):
                runs.setdefault(line["run"], {"copies": [], "logs": []})[name].append(line)
        for published in json.loads((results / "group.json").read_text()):
            if published["run"] not in runs:                 # the one over the network has its own count
                self.assertEqual(published["run"], "network-1")
                continue
            copies, ended = runs[published["run"]].values()
            worlds = [None] * (len(copies) + len(ended) + published["worlds_without"])
            found = summary.totals(published["run"], worlds, ended, copies, [], published["link"])
            del found["planted_failures"]                    # in the calls, which are not published
            self.assertEqual(found, {name: value for name, value in published.items() if name != "planted_failures"})


class Copies(unittest.TestCase):
    """Whole runs of the engine on the simulated cluster."""

    def begin(self, cuts=2, **trouble):
        run = Group(cuts, **trouble)
        self.addCleanup(run.close)
        return run

    def all_right(self, run, worlds, *more):
        result = run.finish(*more)
        self.assertEqual((result["failed"], result["unknown"]), ("0", "0"), run.worlds())
        self.assertEqual(result["worlds"]["passed"], worlds)
        self.assertEqual(run.left(), NOTHING)

    def test_no_message_is_lost_doubled_reordered_or_impossible(self):
        run = self.begin()
        self.all_right(run, 9)
        for note in run.notes():
            self.assertGreater(note["sent"], 20)
            self.assertEqual([note[kind] for kind in KINDS], [0] * 4)

    def test_machines_saved_one_after_the_other_still_agree(self):
        run = self.begin(GROUP_APART="0.2")
        self.all_right(run, 9)
        saves = [call for call in run.calls() if call["call"] == "capture"][:3]
        self.assertGreater(max(save["began"] for save in saves) - min(save["began"] for save in saves), 0.3)

    def test_the_count_sees_an_engine_that_does_not_hold_the_others(self):
        wrong = dict.fromkeys(KINDS, 0)
        for _ in range(5):  # whether a message is under way at a save is chance
            run = self.begin(GROUP_APART="0.2")
            run.module = "engine.tests.unfrozen"
            run.finish("--world-seconds", "6")
            wrong = {kind: wrong[kind] + sum(note[kind] for note in run.notes()) for kind in KINDS}
            if wrong["impossible"] and wrong["lost"]:
                return
        self.fail(f"a broken engine looks right: {wrong}")

    def test_a_machine_that_cannot_be_saved_at_first_is_saved_later(self):
        run = self.begin(GROUP_FAIL="capture 2")
        self.all_right(run, 9)
        self.assertTrue(any(call["planted"] for call in run.calls()))

    def test_a_machine_that_does_not_start_at_first_is_started_later(self):
        run = self.begin(GROUP_FAIL="create 4")
        self.all_right(run, 9)
        self.assertTrue(any(call["planted"] for call in run.calls()))

    def test_without_one_of_its_machines_a_group_has_no_verdict(self):
        run = self.begin(GROUP_FAIL="capture 1")
        result = run.finish("--world-seconds", "2")
        self.assertEqual((result["passed"], result["failed"], result["unknown"]), ("0", "0", "1"))
        self.assertEqual(run.left(), NOTHING)

    def test_copies_that_never_start_are_unknown(self):
        run = self.begin(GROUP_FAIL="create 1")
        result = run.finish("--world-seconds", "5")
        self.assertEqual((result["passed"], result["failed"], result["unknown"]), ("1/9", "0", "8/9"))
        self.assertEqual(run.left(), NOTHING)

    def test_a_machine_that_dies_in_a_copy_has_the_whole_group_start_again(self):
        run = self.begin(cuts=1)
        engine, killed = run.engine("--world-seconds", "4"), None
        while killed is None and engine.poll() is None:
            copies = [found for found in run.left()["machine"] if "disk" in found and "pid" in found]
            if copies:
                with contextlib.suppress(ProcessLookupError):
                    os.kill(copies[0]["pid"], signal.SIGKILL)
                    killed = copies[0]["id"]
            time.sleep(0.01)
        out, said = engine.communicate(timeout=60)
        self.assertIsNotNone(killed)
        self.assertEqual(json.loads(out)["passed"], "1", said)
        self.assertIn("gave no verdict in", said)
        self.assertEqual(run.left(), NOTHING)

    def test_an_engine_killed_at_any_moment_loses_no_message(self):
        seed = int(os.environ.get("SEED", random.randrange(1 << 32)))
        chance = random.Random(seed)
        with self.subTest(seed=seed):
            run = self.begin(GROUP_APART="0.1")
            for _ in range(8):
                engine = run.engine()
                time.sleep(chance.uniform(0.2, 1.2))
                engine.kill()
                engine.communicate()
            self.all_right(run, 9)

    def test_with_room_for_one_group_they_run_one_after_the_other(self):
        run = self.begin(cuts=1)
        run.environment["FAKE_ROOM"] = "3"
        self.all_right(run, 3, "--world-seconds", "8", "--parallel", "1")

    def test_two_groups_that_start_at_once_do_not_keep_each_other_from_starting(self):
        """Once each group kept the machines that did start, and waited for room
        that the other had. Both ended as unknown."""
        run = self.begin(cuts=1)
        run.environment["FAKE_ROOM"] = "3"
        self.all_right(run, 3, "--world-seconds", "8")


if __name__ == "__main__":
    unittest.main()
