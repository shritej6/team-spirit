"""Tests of race.py, record.py and timed.py, with made-up times, calls and worlds.
Run: python3 -m unittest discover -s demo/nginx-start/tests"""

import hashlib
import sys
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
import race  # noqa: E402
import record  # noqa: E402
import timed  # noqa: E402


class OneFuture(unittest.TestCase):
    def test_the_killed_upgrade_and_the_checks_are_timed_apart(self):
        now = [100.0]

        def later(seconds):
            now[0] += seconds

        def future(*_):
            timed.mission.upgrade("master")
            later(5)
            return False, "1 of 20 old connections cut off"

        with mock.patch.object(timed.mission, "upgrade", lambda _: later(2)), \
                mock.patch.object(timed, "time", SimpleNamespace(monotonic=lambda: now[0])), \
                mock.patch.object(timed.mission, "future", future):
            passed, note, times = timed.one(None, 1, [], 3, "now")
        self.assertEqual((passed, note), (False, "1 of 20 old connections cut off"))
        self.assertEqual(times, {"run": 2, "check": 5})

    def test_times_travel_in_the_note_and_come_out_again(self):
        note = timed.with_times("killed: {odd} text", {"run": 1.5})
        self.assertEqual(record.without_times(note), ("killed: {odd} text", {"run": 1.5}))

    def test_a_note_without_times_is_refused(self):
        with self.assertRaises(ValueError):
            record.without_times("killed before step 3")


class Race(unittest.TestCase):
    def test_a_future_without_a_verdict_runs_again_and_then_stays_unknown(self):
        tried = []

        def way(how, number):
            tried.append(number)
            if number == 1 or tried.count(number) < 2:
                raise race.NoVerdict("it took other steps")
            return {"passed": True, "note": "", "times": {}}

        lines = race.run(way, "now", range(2), 1)
        self.assertEqual([(line["number"], line["passed"], line["tries"]) for line in lines],
                         [(0, True, 2), (1, None, 3)])

    def test_all_futures_or_one_many_times(self):
        self.assertEqual(list(race.chosen("3")), [0, 1, 2])
        self.assertEqual(list(race.chosen("30x4")), [30, 30, 30, 30])

    def test_no_more_at_once_than_asked(self):
        lock, now, most = threading.Lock(), [0], [0]
        together = threading.Barrier(3)   # none goes on before three are there at once

        def way(how, number):
            with lock:
                now[0] += 1
                most[0] = max(most[0], now[0])
            together.wait(30)
            with lock:
                now[0] -= 1
            return {"passed": True, "note": "", "times": {}}

        race.run(way, "now", range(12), 3)
        self.assertEqual(most[0], 3)


def name(world):
    """The name that the engine gives to the copy of a world, for its first run."""
    return "qf-12345678-" + hashlib.sha256(f"{world}#0".encode()).hexdigest()[:20]


# What timed-vx.sh notes: began, ended, exit code, id, words. One copy, m1, of machine m0.
CALLS = "\n".join("\t".join(line) for line in [
    ("10", "10.5", "0", "", "machine capture m0 --name point --json"),
    ("10.5", "11", "0", "", "point wait p --json"),
    ("11", "11.2", "0", "d1", f"disk copy b --name {name('root:1')} --json"),
    ("11.2", "11.3", "0", "", "disk wait d1 --json"),
    ("11.3", "11.5", "0", "m1", f"machine create d1 --point p --name {name('root:1')} --json"),
    ("12.0", "12.1", "0", "", "machine stop m0 --force --wait --json"),
    ("12.1", "12.2", "0", "", "machine remove m0 --disks all --json"),
    ("13.0", "13.1", "0", "", "machine stop m1 --force --wait --json"),
    ("13.1", "13.4", "1", "", "machine remove m1 --disks all --json"),
    ("13.9", "14.0", "0", "", "machine remove m1 --disks all --json")]) + "\n"
WORLDS = [
    {"world": "root", "answer": None, "state": "running", "note": ""},
    {"world": "root:0", "answer": "0", "state": "passed", "note": 'ok {"nginx": 1, "run": 0.1, "check": 0.3}'},
    {"world": "root:1", "answer": "1", "state": "failed", "note": 'bad {"nginx": 1, "run": 0.2, "check": 0.7}'}]


class Copies(unittest.TestCase):
    def setUp(self):
        self.lines, self.marks = record.copies(WORLDS, CALLS, "m0")

    def test_each_part_of_a_copy(self):
        times = self.lines[1]["times"]
        self.assertAlmostEqual(times["copy the disk"], 0.3)
        self.assertAlmostEqual(times["start the copy"], 0.2)
        self.assertAlmostEqual(times["wake up"], 0.6)        # 1.5 s to the verdict, less 0.9 s of work
        self.assertAlmostEqual(times["clean up"], 1.0)       # with the try that was refused
        self.assertEqual((self.lines[1]["passed"], self.lines[1]["note"]), (False, "bad"))

    def test_the_first_machine_goes_on_and_is_no_copy(self):
        self.assertNotIn("start the copy", self.lines[0]["times"])
        self.assertAlmostEqual(self.lines[0]["times"]["clean up"], 0.2)

    def test_when_it_was_saved_and_when_the_last_verdict_came(self):
        self.assertEqual(self.marks, {"save": 10.0, "saved": 11.0, "last_verdict": 13.0})

    def test_a_future_without_a_verdict_is_unknown_and_not_passed(self):
        lines, _ = record.copies([*WORLDS, {"world": "root:2", "answer": "2", "state": "running", "note": ""}],
                                 CALLS, "m0")
        self.assertIsNone(lines[2]["passed"])


class Host(unittest.TestCase):
    def test_before_peak_after_and_later(self):
        rows = [{"at": at, "memory": memory} for at, memory in
                [(0, 5), (1, 6), (2, 90), (3, 20), (4, 7), (9, 6)]]
        self.assertEqual(record.levels(rows, "memory", 1.5, 3.5),
                         {"before": 6, "peak": 90, "after": 7, "later": 6})


    def test_processor_time_between_marks(self):
        rows = [{"at": at, "processor": at * 4} for at in range(10)]
        self.assertEqual(record.spent(rows, [1, 2.1, 5]), [4, 12])


class Same(unittest.TestCase):
    def test_a_different_verdict_is_named(self):
        line = lambda way, passed: {"kind": "future", "way": way, "how": "now", "at_once": 4, "run": 1,  # noqa: E731
                                    "number": 3, "passed": passed}
        self.assertEqual(record.differences([line("plain", True), line("copies", True)]), [])
        found = record.differences([line("plain", True), line("copies", True), line("copies", False)])
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["number"], 3)
        self.assertEqual(len(record.differences([line("plain", True), line("copies", None)])), 1)


if __name__ == "__main__":
    unittest.main()
