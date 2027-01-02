"""The report of a failed future, app.incident: python3 -m unittest discover -t . -s app/tests"""

from __future__ import annotations

import io
import json
import re
import shlex
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import unittest
import unittest.mock
from collections import Counter
from contextlib import closing, redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace

from app import incident
from app.cluster import ROOT
from app.compare import NotComparable
from app.incident import CALCULATED, CONFIRMED, OBSERVED, SUSPECTED, NoReport, main, report, text
from app.lineage import RECORDED, trace
from app.tests.test_app import make_run

KINDS = {OBSERVED, CALCULATED, SUSPECTED, CONFIRMED}
STEPS = ["open", "take hold of master", "let run master", "let go of master"]
NO_PROCESS = 'the upgrade cannot be run again: {"error": "no process 7"}'


def recorded(program: str) -> Path:
    [run] = RECORDED.glob(f"{program}-[0-9]*")
    return run


def failed(run: Path) -> list[str]:
    return [entry["id"] for entry in trace(run)["entries"] if entry.get("verdict") == "failed"]


def statements(part: object) -> list[dict]:
    """Every statement in a report, wherever it is."""
    if isinstance(part, dict):
        return [part] if "text" in part else [one for value in part.values() for one in statements(value)]
    return [one for value in part for one in statements(value)] if isinstance(part, list) else []


def words(part: object, kind: str) -> str:
    """All the text of one kind in a part of a report."""
    return " ".join(one["text"] for one in statements(part) if one["kind"] == kind)


class Small(unittest.TestCase):
    """Small runs made here, and the rules one by one."""
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)

    def upgrade(self, name: str, program: str, steps: list[str], problems: dict[int, str]) -> Path:
        """A run that is killed at each step. `problems` are the notes of those that fail."""
        run = make_run(self.folder, name)
        rows = []
        for number in range(len(steps) + 1):
            what = f"killed before step {number}, {steps[number - 1]}" if number else "not killed"
            rows.append((f"root:{number}", "root", str(number), f"1/{len(steps) + 1}", 0.2, f"1/{len(steps) + 1}",
                         "failed" if number in problems else "passed", f"{what}: {problems.get(number, 'nobody cut off')}"))
        with closing(sqlite3.connect(run / "run.db")) as db, db:
            db.execute("DELETE FROM worlds WHERE parent IS NOT NULL")
            db.execute(f"PRAGMA user_version = {sum(name.encode())}")  # app.compare refuses two equal ledgers, and two real runs never have them
            db.executemany("INSERT INTO worlds VALUES (?,?,?,?,?,?,?,?)", rows)
        (run / "steps.json").write_text(json.dumps(steps))
        (run / "about.json").write_text(json.dumps({"program": program, "title": name, "began": 1, "failed_to_run": False}))
        return run

    def test_a_program_that_is_not_known_gets_only_what_is_recorded(self) -> None:
        found = report(make_run(self.folder))
        self.assertEqual((found["future"], found["parent"], found["cause"]), ("root:1", "root", []))
        self.assertIn("wrong", words(found["observed"], OBSERVED))
        self.assertIn("does not note it", words(found["second_try"], OBSERVED))
        self.assertIn("The cause. Nothing", words(found["not_known"], OBSERVED))
        self.assertEqual(found["nearest_passed"]["future"], "root:0")
        self.assertIsNone(found["repeat"]["command"])

    def test_without_a_fixed_version_no_cause_is_confirmed(self) -> None:
        run = self.upgrade("old", "upgrade-before", STEPS, {3: NO_PROCESS})
        self.assertEqual([one["kind"] for one in report(run)["cause"]], [CALCULATED, SUSPECTED])

    def test_a_cause_is_confirmed_only_when_the_fix_took_the_failure_away(self) -> None:
        run = self.upgrade("old", "upgrade-before", STEPS, {3: NO_PROCESS})
        for problems, match, confirmed in (({}, "fixed", True), ({3: NO_PROCESS}, "still", False), ({1: "x"}, "fixed", False)):
            shutil.rmtree(self.folder / "new", ignore_errors=True)
            self.upgrade("new", "upgrade-now", STEPS, problems)
            found = report(run)
            self.assertEqual(found["fixed_version"]["match"], match)
            self.assertEqual(CONFIRMED in [one["kind"] for one in found["cause"]], confirmed, problems)

    def test_without_a_fixed_version_a_cause_of_a_payment_is_suspected(self) -> None:
        run = Path(shutil.copytree(recorded("pay-before"), self.folder / "pay-before-0101-1"))
        causes = report(run)["cause"]
        self.assertTrue(causes)
        self.assertEqual({one["kind"] for one in causes}, {SUSPECTED})

    def test_it_says_where_the_service_was_killed_or_that_it_was_not(self) -> None:
        run = Path(shutil.copytree(recorded("pay-before"), self.folder / "pay-before-0101-1"))
        killed = 0
        for future in failed(run):
            found = report(run, future)
            faults = [one["text"] for one in found["observed"] if "was killed" in one["text"]]
            killed += bool(faults)
            self.assertEqual("before it could answer" in found["killed_before"]["text"], bool(faults), future)
            self.assertEqual("Nothing was killed" in found["killed_before"]["text"], not faults, future)
        self.assertGreater(killed, 0)
        self.assertLess(killed, len(failed(run)))

    def test_a_kill_while_nothing_is_held_has_no_known_cause(self) -> None:
        self.upgrade("new", "upgrade-now", STEPS, {})
        found = report(self.upgrade("old", "upgrade-before", STEPS, {1: NO_PROCESS}))
        self.assertEqual(found["cause"], [])
        self.assertIn("No step was done", found["last_step_done"]["text"])

    def test_without_a_passed_future_none_is_the_nearest(self) -> None:
        found = report(self.upgrade("old", "upgrade-before", STEPS, dict.fromkeys(range(5), NO_PROCESS)))
        self.assertIsNone(found["nearest_passed"]["future"])
        self.assertIn("No future of this run passed", words(found["nearest_passed"]["said"], OBSERVED))

    def test_a_fixed_version_that_cannot_be_compared_confirms_nothing(self) -> None:
        run = self.upgrade("old", "upgrade-before", STEPS, {3: NO_PROCESS})
        self.upgrade("new", "upgrade-now", STEPS, {})
        with unittest.mock.patch("app.incident.compare", side_effect=NotComparable("other chances")):
            found = report(run)
        self.assertIsNone(found["fixed_version"]["match"])
        self.assertIn("cannot be compared: other chances", found["fixed_version"]["said"]["text"])
        self.assertNotIn(CONFIRMED, [one["kind"] for one in found["cause"]])

    def test_what_the_order_of_the_checks_tells(self) -> None:
        for problem, customers, second in (
                ("still not quantum-safe", "only when nobody is cut off", "A second upgrade ended, and then: still not"),
                ("4 old connections cut off", "All 8 new customers got the page", "No second upgrade was tried"),
                ("2 new customers got nothing", "", "No second upgrade was tried")):
            self.assertIn(customers, " ".join(one["text"] for one in incident._served(problem)))
            self.assertEqual(bool(incident._served(problem)), bool(customers))
            self.assertIn(second, incident._second_upgrade(problem)[0]["text"])

    def test_answers_that_are_not_those_of_a_payment_give_no_report(self) -> None:
        def path(*models: str) -> list[dict]:
            return [{"question": {"model": model}, "answer": "none"} for model in models]
        whole = ("request_lost", "killed", "answer_lost") * incident.CUSTOMERS
        self.assertEqual(len(incident._tries(path(*whole))), incident.CUSTOMERS)
        for models, why in ((whole[:-1], "not those of the payment"), (("killed", *whole[1:]), "not those of the payment"),
                            ((*whole, "killed"), "more questions")):
            with self.assertRaisesRegex(NoReport, why):
                incident._tries(path(*models))

    def test_a_payment_whose_note_and_answers_differ_gives_no_report(self) -> None:
        with self.assertRaisesRegex(NoReport, "do not explain its note"):
            incident._first_wrong([incident.Try(1, 1, None)], "order 1 was paid 2 times")

    def test_the_nearest_has_the_fewest_other_errors_but_recorded_results_are_only_names(self) -> None:
        entries = {"root": {"id": "root", "parent": None}} | {
            name: {"id": name, "parent": "root", "answer": answer, "question": {"model": "m"}, "chance": {"path": path}}
            for name, answer, path in (("bad", "1,2", "1/9"), ("near", "1", "1/9"), ("likely", "3,4", "1/2"))}
        for program, nearest in (("pay-before", "near"), ("chip", "likely")):
            case = SimpleNamespace(path=[entries["bad"]], entries=entries, about={"program": program})
            self.assertEqual(incident._by_answers(case, [entries["likely"], entries["near"]])[0]["id"], nearest)

    def test_which_process_is_held_at_each_step(self) -> None:
        steps = ["open a", "take hold of worker 1", "write b", "let go of worker 1", "take hold of master"]
        self.assertEqual([incident._held(steps, number) for number in range(1, 7)], [None, None, "worker 1", "worker 1", None, "master"])

    def test_the_nearest_passed_future_is_the_earlier_of_two_as_near(self) -> None:
        found = report(self.upgrade("old", "upgrade-before", STEPS, {3: NO_PROCESS}))
        self.assertEqual(found["nearest_passed"]["future"], "root:2")
        found = report(self.upgrade("all", "upgrade-before", STEPS, dict.fromkeys((1, 2, 3, 4), NO_PROCESS)), "root:1")
        self.assertEqual(found["nearest_passed"]["future"], "root:0")

    def test_a_note_that_does_not_fit_the_steps_gives_no_report(self) -> None:
        run = self.upgrade("old", "upgrade-before", STEPS, {3: NO_PROCESS})
        (run / "steps.json").write_text(json.dumps(["other"] * 4))
        with self.assertRaises(NoReport):
            report(run)

    def test_a_run_that_the_checker_refused_says_so(self) -> None:
        run = make_run(self.folder)
        (run / "about.json").write_text(json.dumps({"title": "T", "began": 1, "failed_to_run": True}))
        self.assertIn("the checker did not agree", words(report(run)["not_known"], OBSERVED))

    def test_the_command(self) -> None:
        run = str(make_run(self.folder))
        with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
            self.assertEqual(main(run, None, False), 0)
            self.assertEqual(json.loads(out.getvalue())["future"], "root:1")
            self.assertEqual(main(run, "root:1", True), 0)
            self.assertEqual([main(run, "root:0", False), main(run, "root:9", False), main("none", None, False)], [2, 2, 2])
        self.assertIn("[observed]", out.getvalue())
        self.assertIn("root:0 did not fail", err.getvalue())


class MainProcessDied(unittest.TestCase):
    """The 11 futures of upgrade-before in which nginx lost its main process and still served its customers."""

    def setUp(self) -> None:
        self.reports = [report(recorded("upgrade-before"), name) for name in failed(recorded("upgrade-before"))]
        self.gone = [one for one in self.reports if "found no process 25" in words(one["process_state"], OBSERVED)]

    def test_they_are_11_of_33_and_the_rest_cut_customers_off(self) -> None:
        self.assertEqual(len(self.reports), 33)
        self.assertEqual([one["future"] for one in self.gone], [f"root:{number}" for number in range(30, 41)])
        for one in self.reports:
            self.assertEqual("old connections cut off" in words(one["observed"], OBSERVED), one not in self.gone)

    def test_that_customers_were_served_is_calculated_from_the_order_of_the_checks(self) -> None:
        for one in self.gone:
            self.assertIn("every old connection still answered", words(one["observed"], CALCULATED))

    def test_only_three_machines_were_looked_into(self) -> None:
        looked = {one["future"] for one in self.gone if "Process 25 is gone" in words(one["process_state"], OBSERVED)}
        self.assertEqual(looked, {"root:30", "root:31", "root:32"})
        for one in self.reports:
            inside = one["future"] in looked
            self.assertEqual("Nobody looked into" in words(one["process_state"], OBSERVED), not inside)
            self.assertEqual("? a page" in words(one["process_state"], OBSERVED), inside)
            self.assertEqual("Which processes" in words(one["not_known"], OBSERVED), one in self.gone and not inside)

    def test_a_crash_is_never_more_than_suspected(self) -> None:
        for one in self.reports:
            self.assertIn("crashed", words(one["cause"], SUSPECTED))
            self.assertNotIn("crashed", " ".join(words(one, kind) for kind in KINDS - {SUSPECTED}))

    def test_the_fix_has_six_of_these_steps_and_not_the_others(self) -> None:
        self.assertEqual(Counter(one["fixed_version"]["match"] for one in self.reports), {"fixed": 6, "gone": 27})
        self.assertEqual(Counter(one["fixed_version"]["match"] for one in self.gone), {"fixed": 2, "gone": 9})


class CountedRequests(Small):
    def test_the_counts_of_a_newer_run_stand_apart_and_hide_nothing(self) -> None:
        """Every newer note holds the words "new customers", also when none was turned away."""
        counts = " (old connections: 20 requests answered before the upgrade, 40 of 40 after; new customers: 16 of 16 served)"
        older = report(self.upgrade("older-0101-000001", "upgrade-before", STEPS, {2: NO_PROCESS}), "root:2")
        newer = report(self.upgrade("newer-0101-000002", "upgrade-before", STEPS, {2: NO_PROCESS + counts}), "root:2")
        said = [one["text"] for one in newer["observed"]]
        self.assertEqual(said[:-1], [one["text"] for one in older["observed"]])
        self.assertIn("40 of 40 after", said[-1])
        self.assertEqual(newer["first_disagreement"], older["first_disagreement"])


class Recorded(unittest.TestCase):
    """The recorded runs: every ninth failed future of each, and the likeliest."""

    def test_every_statement_has_a_kind_and_a_source(self) -> None:
        for run in sorted(path.parent for path in RECORDED.glob("*/about.json")):
            for name in failed(run)[::9]:
                with self.subTest(f"{run.name} {name}"):
                    found = report(run, name)
                    self.assertTrue(all(one["kind"] in KINDS and one["text"] and one["from"] for one in statements(found)))
                    self.assertNotRegex(json.dumps(found), r"(mch|pnt)_[0-9a-f]|/Users/|/home/")
                    self.assertIn(name, text(found))

    def test_only_a_merged_fix_confirms_a_cause(self) -> None:
        kinds = {program: {one["kind"] for one in report(recorded(program))["cause"]}
                 for program in ("upgrade-before", "pay-before", "pay-usual", "vote", "nvidia", "chip")}
        self.assertEqual([program for program, found in kinds.items() if CONFIRMED in found], ["upgrade-before", "pay-before", "pay-usual"])
        self.assertEqual((kinds["vote"], kinds["nvidia"], kinds["chip"]), ({CALCULATED}, {SUSPECTED}, set()))

    def test_a_run_without_a_failure_has_no_report(self) -> None:
        for program in ("upgrade-now", "pay-now"):
            with self.assertRaisesRegex(NoReport, "no future of"):
                report(recorded(program))

    def test_the_fixes_that_are_named_are_in_the_history(self) -> None:
        sources = " ".join(one["from"] for program in ("upgrade-before", "pay-before") for one in report(recorded(program))["cause"])
        for commit, number in set(re.findall(r"merged fix (\w+) \((#\d+)\)", sources)):
            done = subprocess.run(["git", "show", "-s", "--format=%s", commit], cwd=ROOT, capture_output=True, text=True)
            if done.returncode:
                self.skipTest(f"commit {commit} is not in this copy of the repository")
            self.assertIn(number, done.stdout)


class Repeating(unittest.TestCase):
    """The commands that the reports give, as far as this computer can run them."""

    def run_command(self, command: str) -> str:
        done = subprocess.run(["bash", "-c", command.replace("python3", shlex.quote(sys.executable))],
                              cwd=ROOT, capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout.splitlines()[-1]

    def test_a_payment_fails_in_the_same_way_again(self) -> None:
        for program, every in (("pay-before", 40), ("pay-usual", 12)):
            for name in failed(recorded(program))[::every]:
                with self.subTest(f"{program} {name}"):
                    again = report(recorded(program), name)["repeat"]
                    self.assertEqual(json.loads(self.run_command(again["command"])), json.loads(again["gives"]))

    def test_the_upgrade_is_asked_for_the_same_step(self) -> None:
        """Without nginx and ptrace. It shows only that the mission reads the command as the report means it."""
        sys.path.insert(0, str(ROOT / "demo/upgrade"))
        self.addCleanup(sys.path.remove, str(ROOT / "demo/upgrade"))
        names = set(sys.modules)
        self.addCleanup(lambda: [sys.modules.pop(name) for name in set(sys.modules) - names])
        before = list(sys.path)
        import mission
        self.addCleanup(lambda: sys.path.__setitem__(slice(None), before))
        given = shlex.split(report(recorded("upgrade-before"), "root:35")["repeat"]["command"])[3:]
        with tempfile.NamedTemporaryFile("w") as pid, unittest.mock.patch.multiple(
                mission, Customers=unittest.mock.DEFAULT, Server=unittest.mock.DEFAULT, future=unittest.mock.DEFAULT) as stood_in:
            pid.write("25")
            pid.flush()
            stood_in["future"].return_value = (False, "")
            self.assertEqual(given[1], "/run/nginx.pid")
            with redirect_stdout(io.StringIO()):
                mission.main(given[0], pid.name, str(ROOT / given[2]), *given[3:])
        _, master, known, number, how, late = stood_in["future"].call_args.args
        self.assertEqual((master, known[number - 1], number, how, late), (25, "master runs our call", 35, "before", 0))

    def test_nvidias_program_is_given_the_same_errors(self) -> None:
        """Without NVIDIA's decoder: a stand-in says which errors it was given."""
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "reproduce.py").write_text(
                "seen = []\nclass D:\n    def clear_corrections(self): pass\ndef make_decoder(_): return D()\n"
                "def sample_shot(errors, _):\n    seen.extend(errors.random() for _ in range(68))\n    return None, None\n"
                "def decode(*_): return [n for n, one in enumerate(seen) if one == 0]\n")
            run = recorded("nvidia")
            name = next(name for name in failed(run) if "," in name)
            command = report(run, name)["repeat"]["command"].replace("repro/cudaq-qec-1010", folder)
            self.assertIn(f"[{name.partition(':')[2].replace(',', ', ')}]", json.loads(self.run_command(command))["note"])


if __name__ == "__main__":
    unittest.main()
