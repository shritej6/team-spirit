"""Where each execution of a run comes from, app.lineage: python3 -m unittest discover -t . -s app/tests"""

from __future__ import annotations

import io
import json
import sqlite3
import tempfile
import unittest
from collections import Counter
from contextlib import closing, redirect_stderr, redirect_stdout
from fractions import Fraction
from pathlib import Path

from app.lineage import RECORDED, _sums, hashed, main, trace
from app.tests.test_app import make_run

POINT = "pnt_0123456789abcdef0123"


class Small(unittest.TestCase):
    """The small ledger of test_app, changed in one place by each test."""
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.run_folder = make_run(Path(temporary.name))

    def change(self, *commands: str) -> None:
        with closing(sqlite3.connect(self.run_folder / "run.db")) as db, db:
            for command in commands:
                db.execute(command)

    def entries(self) -> dict[str, dict]:
        return {entry["id"]: entry for entry in trace(self.run_folder)["entries"]}

    def test_a_ledger_without_the_newer_columns_says_not_known(self) -> None:
        found = self.entries()
        self.assertEqual((found["root"]["kind"], found["root"]["points"], found["root"]["all_answers_listed"]),
                         ("question", None, None))
        one = found["root:1"]
        self.assertEqual((one["kind"], one["parent"], one["depth"], one["answer"], one["tries"], one["server"]),
                         ("execution", "root", 1, "1", 2, "b"))
        self.assertEqual(one["chance"], {"answer": "1/8", "path": "1/8", "about": 0.125})
        self.assertEqual((one["verdict"], one["verdicts"], one["repeated"]), ("failed", None, None))

    def test_an_execution_without_a_verdict_has_none(self) -> None:
        silent = self.entries()["root:2"]
        self.assertEqual((silent["kind"], silent["state"], silent["verdict"]), ("execution", "silent", None))
        self.assertEqual(trace(self.run_folder)["sums"]["no_verdict"], "1/8")

    def test_a_future_that_never_ran_is_no_execution(self) -> None:
        self.change("UPDATE worlds SET state = 'planned' WHERE name = 'root:2'")
        found = trace(self.run_folder)
        self.assertEqual(found["counts"], {"question": 1, "execution": 2, "never run": 1})
        self.assertEqual(found["sums"]["never_run"], "1/8")
        self.change("INSERT INTO machines VALUES ('m9', 'root:2')")
        self.assertEqual(self.entries()["root:2"]["kind"], "execution")

    def test_ids_of_machines_and_points_do_not_get_out(self) -> None:
        self.change("ALTER TABLE splits ADD COLUMN points TEXT", "ALTER TABLE splits ADD COLUMN whole INTEGER",
                    f"""UPDATE splits SET points = '["{POINT}"]', whole = 1,
                        question = '{{"kind": "measure", "machine": "m1", "qubit": 0}}'""")
        text, found = json.dumps(trace(self.run_folder)), self.entries()
        for secret in (POINT, '"m1"', '"m2"', '"m3"'):
            self.assertNotIn(secret, text)
        self.assertEqual(found["root"]["points"], [hashed(POINT)])
        self.assertEqual(found["root:1"]["question"], {"kind": "measure", "qubit": 0})
        self.assertEqual(found["root:0"]["began_as"], {"how": "went on", "from": None, "points": None})
        self.assertEqual(found["root:1"]["began_as"], {"how": "copy", "from": "root", "points": [hashed(POINT)]})

    def test_repeated_says_how_many_verdicts(self) -> None:
        self.change("ALTER TABLE worlds ADD COLUMN runs INTEGER", "UPDATE worlds SET runs = 1",
                    "UPDATE worlds SET runs = 2 WHERE name = 'root:0'")
        found = self.entries()
        self.assertEqual([found[name]["repeated"] for name in ("root:0", "root:1")], [True, False])

    def test_parts_that_are_not_the_whole_are_said(self) -> None:
        entry = {"kind": "execution", "verdict": "passed", "chance": {"path": "3/4"}}
        self.assertEqual(_sums([entry], [])["problems"], ["the chances of the run do not add to 1"])
        self.assertTrue(_sums([entry, {**entry, "chance": {"path": "1/4"}}], [])["ok"])

    def test_chances_that_do_not_add_up_are_found(self) -> None:
        self.assertTrue(trace(self.run_folder)["sums"]["ok"])
        for spoil in ("UPDATE worlds SET p = '1/4', weight = '1/4' WHERE name = 'root:1'",
                      "UPDATE worlds SET p = '1/8', weight = '1/9' WHERE name = 'root:1'"):
            self.change(spoil)
            sums = trace(self.run_folder)["sums"]
            self.assertFalse(sums["ok"])
            self.assertEqual(len(sums["problems"]), 1, sums)

    def test_a_missing_answer_is_what_remains_unless_all_are_said_to_be_listed(self) -> None:
        self.change("DELETE FROM worlds WHERE name = 'root:2'")
        found = trace(self.run_folder)
        self.assertEqual((found["sums"]["ok"], found["sums"]["not_listed"], found["entries"][0]["remaining"]),
                         (True, "1/8", "1/8"))
        self.change("ALTER TABLE splits ADD COLUMN whole INTEGER", "UPDATE splits SET whole = 1")
        self.assertFalse(trace(self.run_folder)["sums"]["ok"])

    def test_the_command(self) -> None:
        with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
            self.assertEqual(main(str(self.run_folder)), 0)
            self.assertEqual(json.loads(out.getvalue())["run"], "one")
            self.assertEqual(main("no-such-run"), 2)
            self.change("UPDATE worlds SET weight = '1/2' WHERE name = 'root:1'")
            self.assertEqual(main(str(self.run_folder)), 1)
        self.assertIn("no-such-run", err.getvalue())


class Recorded(unittest.TestCase):
    """Every run in results/app. The numbers are those of their ledgers."""

    # Executions, questions, and futures that never ran.
    COUNTS = {"chip": (284, 1, 0), "nvidia": (1000, 1, 2), "pay-before": (150, 657, 508), "pay-now": (150, 657, 508),
              "pay-usual": (150, 657, 508), "upgrade-before": (95, 1, 0), "upgrade-now": (53, 1, 0), "vote": (1000, 1, 10)}

    def test_all_eight(self) -> None:
        runs = sorted(path.parent for path in RECORDED.glob("*/about.json"))
        self.assertEqual(len(runs), 8)
        for run in runs:
            with self.subTest(run.name):
                found, known = trace(run), self.COUNTS[run.name.partition("-0101-")[0]]
                self.assertEqual(found["counts"], {kind: number for kind, number in
                                 zip(("execution", "question", "never run"), known) if number})
                self.assertEqual((found["sums"]["ok"], found["sums"]["problems"]), (True, []))
                parts = ("passed", "failed", "never_run", "not_listed", "no_verdict")
                self.assertEqual(sum(Fraction(found["sums"][part]) for part in parts), 1)
                self.assertNotRegex(json.dumps(found), r"(mch|pnt)_[0-9a-f]")

    def test_copies_that_were_lost_with_a_server_count_as_more_tries(self) -> None:
        [run] = RECORDED.glob("vote-*")
        tries = Counter(entry["tries"] for entry in trace(run)["entries"] if entry["kind"] == "execution")
        self.assertEqual(tries, {1: 990, 2: 10})

    def test_a_payment_goes_on_through_several_questions(self) -> None:
        [run] = RECORDED.glob("pay-before-*")
        found = {entry["id"]: entry for entry in trace(run)["entries"]}
        first = found["root:" + ".".join(["none"] * 9)]
        self.assertEqual((first["depth"], first["began_as"]["how"]), (9, "went on"))
        looked = [entry["id"] for entry in found.values() if "looked into" in entry.get("evidence", [])]
        self.assertEqual(len(looked), 3)
        copies = [entry for entry in found.values() if entry["kind"] == "execution" and entry["began_as"]["how"] == "copy"]
        self.assertEqual(len(copies), 149)
        self.assertTrue(all(entry["id"].startswith(entry["began_as"]["from"]) for entry in copies))


if __name__ == "__main__":
    unittest.main()
