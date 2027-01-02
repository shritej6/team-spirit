"""Tests of the plan of futures, the note on the disk, and summary.py with made-up
records. Each planted fault must fail its own check and no other.
Run: python3 -m unittest discover -s demo/same/tests"""

import copy
import json
import sqlite3
import sys
import tempfile
import unittest
from fractions import Fraction
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import futures  # noqa: E402
import summary  # noqa: E402
from alive import BEFORE, Note  # noqa: E402

OLD, NEW = ["open x", futures.FIRST, "open x", futures.FIRST], ["open x", futures.FIRST]
STATE = {"marker": "aa", "kernel": "bb", "answered": 81, "noted_by_nginx": 81, "nginx": ["7 started at 9"],
         "customers_process": "8 started at 9", "connections": 20, "sockets": "cc",
         "writes_in_memory": [BEFORE], "write_on_disk": BEFORE}
LEDGER = "CREATE TABLE splits (points TEXT); CREATE TABLE machines (machine TEXT);"


class Futures(unittest.TestCase):
    def test_every_step_of_both_versions_and_two_controls(self):
        plan = futures.futures(OLD, NEW, "all")
        self.assertEqual([one["version"] for one in plan], ["none"] * 2 + ["before"] * 5 + ["now"] * 3)
        self.assertEqual([one["kill_at"] for one in plan[2:]], [0, 1, 2, 3, 4, 0, 1, 2])
        self.assertEqual(plan[6]["step"], f"{futures.FIRST}, time 2")

    def test_shares_are_equal_and_add_to_one(self):
        shares = futures.models(futures.futures(OLD, NEW, "all"))["future"]["one_of"]
        self.assertEqual(sum(map(Fraction, shares)), 1)
        self.assertEqual(len(set(shares)), 1)

    def test_the_first_try_is_one_matched_step(self):
        plan = futures.futures(OLD, NEW, "first")
        self.assertEqual([(one["version"], one["kill_at"]) for one in plan[2:]], [("before", 2), ("now", 2)])
        with self.assertRaises(SystemExit):
            futures.futures(OLD, ["open x"], "first")


class OnDisk(unittest.TestCase):
    def test_the_note_is_what_was_written_last(self):
        with tempfile.TemporaryDirectory() as folder:
            note = Note(Path(folder) / "note")
            for text in ("a longer text", "short"):
                note.write(text)
                self.assertEqual(note.read(), text)


class Summary(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.run_of("fresh", "fresh", {**STATE, "marker": "dd", "kernel": "ee"})

    def run_of(self, name, which, state=STATE, change=lambda notes: None, points=("point-id",)):
        """Writes the files of one run. `change` can plant a fault in its notes."""
        plan = futures.futures(OLD, NEW, which)
        notes = []
        for number, one in enumerate(plan):
            mine = f"future {number} wrote this"
            failed = one["version"] == "before" and futures.FIRST in one["step"]
            left = {"connections_the_same": 4 if failed else 20, "nginx_the_same": 1, "marker": state["marker"],
                    "writes_in_memory": [BEFORE, mine], "write_on_disk": mine}
            notes.append({"future": number, **one, "found": copy.deepcopy(state), "changed_since_the_save": [],
                          "left": left, "files_with_marker": [], "files_with_own_write": ["/note"],
                          "state": "failed" if failed else "passed"})
        change(notes)
        rows = [{"world": "root", "parent": None, "answer": None, "state": "running", "note": ""}]
        rows += [{"world": f"root:{n}", "parent": "root", "answer": str(n), "state": one["state"],
                  "note": f"words\n{json.dumps(one)}" if one["state"] != "running" else ""} for n, one in enumerate(notes)]
        (self.folder / f"{name}.plan").write_text(json.dumps(plan))
        (self.folder / f"{name}.worlds").write_text("".join(json.dumps(row) + "\n" for row in rows))
        (self.folder / f"{name}.checked").write_text('{"ok": true, "worlds": 11, "F": "1/5", "P": "4/5", "U": "0"}')
        db = sqlite3.connect(self.folder / f"{name}.db")
        db.executescript(LEDGER)
        db.executemany("INSERT INTO splits VALUES (?)", [(json.dumps([point]),) for point in points])
        db.commit()
        db.close()

    def failed(self, **how):
        """The names of the checks that failed in a run with this fault, and the result."""
        self.run_of("all", "all", **how)
        said = summary.summarize(self.folder, "all", 4)
        self.assertEqual(said["ok"], all(one["state"] == "passed" for one in said["checks"].values()))
        return {name for name, one in said["checks"].items() if one["state"] != "passed"}, said

    def test_a_good_run(self):
        failed, said = self.failed()
        self.assertEqual(failed, set())
        self.assertEqual(said["versions"]["before"], {"futures": 5, "passed": 3, "failed": 2})
        self.assertEqual(said["versions"]["now"], {"futures": 3, "passed": 3})
        self.assertEqual(said["matched_steps"]["counts"], {"passed in both": 2, "fixed": 1})
        self.assertEqual(said["matched_steps"]["only_in_one_version"]["before"], {"passed": 1, "failed": 1})
        self.assertNotIn("point-id", json.dumps(said))

    def test_two_saves_are_not_one(self):
        self.assertEqual(self.failed(points=("a", "b"))[0], {"saved_once"})

    def test_another_marker_in_one_future(self):
        def change(notes):
            notes[5]["found"]["marker"] = "zz"
        self.assertEqual(self.failed(change=change)[0], {"same_marker", "same_running_state"})

    def test_another_connection_in_one_future(self):
        def change(notes):
            notes[5]["found"]["sockets"] = "zz"
        self.assertEqual(self.failed(change=change)[0], {"same_running_state"})

    def test_a_write_that_a_sibling_sees(self):
        def change(notes):
            notes[5]["found"]["write_on_disk"] = "future 4 wrote this"
        self.assertEqual(self.failed(change=change)[0], {"same_running_state", "writes_stay_apart"})

    def test_a_marker_that_comes_from_the_disk(self):
        def change(notes):
            notes[1]["files_with_marker"] = ["/etc/marker"]
        self.assertEqual(self.failed(change=change)[0], {"marker_in_no_file"})
        self.run_twice_the_same()

    def run_twice_the_same(self):
        (self.folder / "fresh.db").unlink()
        (self.folder / "all.db").unlink()
        self.run_of("fresh", "fresh", STATE)
        self.assertEqual(self.failed()[0], {"another_machine_differs"})

    def test_a_control_that_lost_a_connection(self):
        def change(notes):
            notes[1]["left"]["connections_the_same"] = 19
        self.assertEqual(self.failed(change=change)[0], {"control_right"})

    def test_a_future_without_a_verdict_is_never_good(self):
        def change(notes):
            notes[5]["state"] = "running"
        failed, said = self.failed(change=change)
        self.assertEqual(failed, {"every_future_has_a_verdict"})
        self.assertEqual(said["proves"], [])


if __name__ == "__main__":
    unittest.main()
