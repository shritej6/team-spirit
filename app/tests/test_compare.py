"""The comparison of two versions, app.compare: python3 -m unittest discover -t . -s app/tests"""

from __future__ import annotations

import contextlib
import io
import json
import shutil
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from app.cluster import ROOT
from app.compare import NotComparable, compare, main
from app.runs import NotAllowed, Runs


class Comparing(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)

    def killed(self, name: str, steps: list[str], states: str, program: str = "upgrade-before", well: bool = True) -> Path:
        """A run that is killed at each step. `states` has a letter for each future: p, f or s."""
        run = self.folder / name
        run.mkdir()
        full = {"p": "passed", "f": "failed", "s": "silent"}
        with closing(sqlite3.connect(run / "run.db")) as db, db:
            db.execute("CREATE TABLE worlds (name, parent, answer, p, chance, weight, state, note)")
            db.execute("CREATE TABLE machines (machine, world)")
            db.execute("CREATE TABLE splits (world, question)")
            db.execute("INSERT INTO worlds VALUES ('root', NULL, '', '1', 1, '1', 'split', '')")
            db.executemany("INSERT INTO worlds VALUES (?, 'root', ?, '1/9', 0.1, '1/9', ?, '')",
                           [(f"root:{n}", str(n), full[state]) for n, state in enumerate(states)])
            db.execute("""INSERT INTO splits VALUES ('root', '{"kind": "draw", "model": "kill"}')""")
        (run / "steps.json").write_text(json.dumps(steps))
        (run / "about.json").write_text(json.dumps({"program": program, "title": name, "began": 1, "failed_to_run": not well}))
        return run

    def kinds(self, old: Path, new: Path) -> dict[str, str]:
        return {row["story"]: row["kind"] for row in compare(old, new)["rows"]}

    def test_steps_are_matched_by_what_they_do(self) -> None:
        old = self.killed("old", ["open", "write", "write", "call"], "ppffp")
        new = self.killed("new", ["open", "write", "call", "check"], "ppppf", "upgrade-now")
        self.assertEqual(self.kinds(old, new), {
            "not killed": "same", "open": "same", "write": "fixed", "write, time 2": "gone", "call": "same", "check": "new"})

    def test_a_future_without_a_result_is_unknown(self) -> None:
        old, new = self.killed("old", ["a", "b"], "pfs"), self.killed("new", ["a", "b"], "psp", "upgrade-now")
        self.assertEqual(self.kinds(old, new), {"not killed": "same", "a": "unknown", "b": "unknown"})

    def test_what_cannot_be_compared_is_refused(self) -> None:
        old = self.killed("old", ["a"], "pf")
        for name, more in (("other", {"program": "vote"}), ("half", {"program": "upgrade-now", "well": False})):
            with self.assertRaises(NotComparable):
                compare(old, self.killed(name, ["a"], "pp", **more))
        with self.assertRaisesRegex(NotComparable, "no record for"):
            compare(old, self.killed("short", ["a", "b"], "pp", "upgrade-now"))

    def test_a_note_of_another_step_is_refused(self) -> None:
        old, new = self.killed("old", ["open", "write"], "ppf"), self.killed("new", ["open", "write"], "ppp", "upgrade-now")
        def note(text: str) -> None:
            with closing(sqlite3.connect(old / "run.db")) as db, db:
                db.execute("UPDATE worlds SET note = ? WHERE name = 'root:2'", (text,))
        note("killed before step 2, write: cut off")
        self.assertEqual(self.kinds(old, new)["write"], "fixed")
        for text in ("killed before step 1, open: cut off", "killed before step 2, open: cut off", "not killed: nobody cut off"):
            note(text)
            with self.subTest(text), self.assertRaisesRegex(NotComparable, "of another step"):
                compare(old, new)

    def test_one_ledger_twice_is_refused(self) -> None:
        old, new = self.killed("old", ["a"], "pf"), self.killed("new", ["a"], "pp", "upgrade-now")
        shutil.copy(old / "run.db", new / "run.db")
        with self.assertRaisesRegex(NotComparable, "the same ledger"):
            compare(old, new)

    def test_a_run_alone_has_nothing_to_compare(self) -> None:
        self.killed("old", ["a"], "pf")
        runs = Runs(self.folder, None)
        self.assertFalse(runs.show("old")["comparable"])
        for name in ("old", "none", "../old"):
            with self.assertRaises(NotAllowed):
                runs.compare(name)


class Refused(unittest.TestCase):
    """One wrong record in a copy of a real run. Each must be refused, or a count would be wrong."""

    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)

    def copy(self, program: str) -> Path:
        [run] = (ROOT / "results/app").glob(f"{program}-[0-9]*")
        return Path(shutil.copytree(run, self.folder / program))

    def refused(self, why: str, before: str, after: str, *statements: str, steps: object = None) -> None:
        """Changes the first run with these statements. The comparison must be refused in both orders."""
        runs = [self.copy(before), self.copy(after)]
        with closing(sqlite3.connect(runs[0] / "run.db")) as db, db:
            # The engine's tables refuse a wrong record. This copy of the table has no such rules.
            db.execute("CREATE TABLE free AS SELECT * FROM worlds")
            db.execute("DROP TABLE worlds")
            db.execute("ALTER TABLE free RENAME TO worlds")
            for statement in statements:
                self.assertGreater(db.execute(statement).rowcount, 0, statement)
        if steps is not None:
            (runs[0] / "steps.json").write_text(json.dumps(steps))
        for pair in (runs, runs[::-1]):
            with self.assertRaisesRegex(NotComparable, why):
                compare(*pair)
        with contextlib.redirect_stderr(io.StringIO()) as said:
            self.assertEqual(main(*map(str, runs)), 2)
        self.assertRegex(said.getvalue(), why)
        for run in runs:
            shutil.rmtree(run)

    def upgrade(self, why: str, *statements: str, steps: object = None) -> None:
        self.refused(why, "upgrade-before", "upgrade-now", *statements, steps=steps)

    def payment(self, why: str, *statements: str) -> None:
        self.refused(why, "pay-before", "pay-now", *statements)

    def again(self, where: str, **other: str) -> str:
        """Writes a record a second time, with something else in it."""
        columns = ["name", "parent", "answer", "p", "weight", "chance", "state", "note"]
        return (f"INSERT INTO worlds ({', '.join(columns)}) SELECT {', '.join(other.get(c, c) for c in columns)}"
                f" FROM worlds WHERE {where} LIMIT 1")

    def test_one_future_twice(self) -> None:
        self.upgrade("two records for root:7", self.again("name = 'root:7'"))
        self.payment("two records for root:", self.again("state = 'passed'"))

    def test_two_verdicts(self) -> None:
        self.upgrade("two verdicts for", self.again("state = 'failed'", state="'passed'"))
        self.upgrade("two verdicts for more", self.again("state = 'failed'", state="'passed'", name="'more'"))
        self.payment("two verdicts for", self.again("state = 'failed'", state="'passed'"))

    def test_a_number_that_no_step_has(self) -> None:
        self.upgrade("cannot be, in root:-1", self.again("name = 'root:7'", name="'root:-1'", answer="'-1'"))
        self.upgrade("cannot be, in root:07", self.again("name = 'root:7'", name="'root:07'", answer="'07'"))
        self.upgrade("no step 95, only 0 to 94", self.again("name = 'root:7'", name="'root:95'", answer="'95'"))
        self.upgrade("no step none", self.again("name = 'root:7'", name="'root:none'", answer="'none'"))

    def test_an_answer_that_cannot_be(self) -> None:
        self.payment("cannot be, in root:-1", self.again("name = 'root:0'", name="'root:-1'", answer="'-1'", state="'passed'"))

    def test_a_step_without_a_record(self) -> None:
        self.upgrade("no record for: check connections", "DELETE FROM worlds WHERE name = 'root:1'")

    def test_two_steps_with_one_name(self) -> None:
        steps = json.loads(next((ROOT / "results/app").glob("upgrade-before-*/steps.json")).read_text())
        twice = next(step for step in steps[1:] if steps[1:].count(step) > 1)
        self.upgrade("two steps with one name", steps=[f"{twice}, time 2", *steps[1:]])
        self.upgrade("two steps with one name: not killed", steps=["not killed", *steps[1:]])
        self.upgrade("not a list of steps", steps={"a": 1})

    def test_a_wrong_parent(self) -> None:
        self.upgrade("wrong parent for root:7", "UPDATE worlds SET parent = 'root:6' WHERE name = 'root:7'")
        self.upgrade("wrong parent for root:7.0", "UPDATE worlds SET state = 'split' WHERE name = 'root:7'",
                     self.again("name = 'root:8'", name="'root:7.0'", parent="'root:7'", answer="'0'"))
        last = "name = (SELECT name FROM worlds WHERE state = 'failed' LIMIT 1)"
        self.payment("wrong parent for", f"UPDATE worlds SET parent = 'root:5' WHERE {last}")
        self.payment("wrong parent for", f"UPDATE worlds SET parent = name WHERE {last}")
        self.payment("did not split", "UPDATE worlds SET state = 'passed' WHERE name = 'root:0'")

    def test_two_beginnings(self) -> None:
        self.payment("not one beginning", self.again("name = 'root'", name="'other'", answer="'x'"))

    def test_other_models(self) -> None:
        self.payment("asks about: .*disk_full", "UPDATE splits SET question = replace(question, 'killed', 'disk_full')")
        self.upgrade("asks about: kill, other", "UPDATE splits SET question = replace(question, '\"kill\"', '\"other\"')")
        self.payment("does not say what was asked", "UPDATE splits SET question = '{}' WHERE world = 'root'")
        self.payment("another chance", "UPDATE worlds SET chance = chance / 2 WHERE state = 'failed'")

    def test_a_run_that_cannot_be_read_gives_2_and_not_1(self) -> None:
        old, new = self.copy("upgrade-before"), self.copy("upgrade-now")
        (old / "steps.json").unlink()
        with self.assertRaisesRegex(NotComparable, "what its steps are"):
            compare(old, new)
        (new / "run.db").write_bytes(b"not a database" * 99)
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(main(str(new), str(new)), 2)


class Recorded(unittest.TestCase):
    """The runs in results/app, with the counts that are known for them."""

    def counts(self, program: str) -> dict[str, int]:
        [run] = (ROOT / "results/app").glob(f"{program}-[0-9]*")
        return Runs(run.parent, None).compare(run.name)["counts"]

    def test_the_fixed_upgrade(self) -> None:
        found = {"same": 47, "left": 15, "fixed": 6, "gone": 27}
        self.assertEqual(self.counts("upgrade-before"), found)
        self.assertEqual(self.counts("upgrade-now"), found)

    def test_the_payment(self) -> None:
        self.assertEqual(self.counts("pay-before"), {"same": 20, "fixed": 130})
        self.assertEqual(self.counts("pay-usual"), {"same": 123, "fixed": 27})


if __name__ == "__main__":
    unittest.main()
