"""./run verify never says that all agree when it does not know that: python3 -m unittest discover -t . -s app/tests"""

from __future__ import annotations

import contextlib
import io
import json
import shutil
import sqlite3
import tempfile
import unittest
import unittest.mock
from contextlib import closing
from pathlib import Path

from app import published, verify
from app.cluster import ROOT
from app.record import ENDED

RECORDED = ROOT / "results/app"


class Folders(unittest.TestCase):
    """Copies of the real runs, in which a test makes something wrong. Steps 3 and 4 are replaced:
    the shop takes about a minute, and CI runs `./run verify` itself."""

    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name) / "app"
        found = unittest.mock.patch.object(verify, "control", lambda *_: "the checker found it")
        again = unittest.mock.patch.object(verify, "repeat", lambda *_: 150)
        for patch in (found, again):
            patch.start()
            self.addCleanup(patch.stop)

    def copy(self, *programs: str) -> None:
        """The real runs of these missions, or all eight."""
        for path in RECORDED.iterdir():
            if not programs or path.name[:-12] in programs:
                shutil.copytree(path, self.folder / path.name)

    def one(self, program: str) -> Path:
        """The copied run of this mission."""
        [path] = self.folder.glob(f"{program}-[0-9]*")
        return path

    def verify(self, *only: str) -> tuple[int, str, str]:
        """Exit code, all that was printed, and its last line."""
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = verify.main(self.folder, list(only))
        return code, out.getvalue(), out.getvalue().splitlines()[-1]

    def refused(self, word: str, why: str, *only: str) -> None:
        """The check must end with 2, name what is wrong, and not say that anything agrees at the end."""
        code, text, last = self.verify(*only)
        self.assertEqual(code, 2, text)
        self.assertRegex(text, f"(?m)^{word.upper()}  .*{why}")
        self.assertIn(word, last)
        self.assertNotIn("agree", last)


class Whole(Folders):
    def test_the_real_eight_are_complete(self) -> None:
        self.copy()
        code, text, last = self.verify()
        self.assertEqual((code, text.count("\nok  ")), (0, 8 + 8 + 1 + 3 + 1), text)
        self.assertIn("Complete: all 8", last)

    def test_a_partial_check_says_so_in_its_last_line(self) -> None:
        self.copy("chip", "upgrade-now")
        code, text, last = self.verify("chip", "upgrade-now")
        self.assertEqual(code, 0, text)
        self.assertTrue(last.startswith("Partial: 2 of 8"), last)
        self.assertNotIn("Complete", text)
        self.refused("missing", "there is no vote", "chip", "vote")

    def test_a_disagreement_is_1_also_when_a_run_is_missing(self) -> None:
        self.copy("chip")
        with unittest.mock.patch.object(verify, "totals", lambda *_: "other numbers"):
            code, text, last = self.verify()
        self.assertEqual(code, 1, text)
        self.assertIn("7 missing", last)
        self.assertIn("1 disagreed", last)


class NotWhole(Folders):
    def test_no_folder(self) -> None:
        self.refused("missing", "there is no")

    def test_an_empty_folder(self) -> None:
        self.folder.mkdir()
        self.assertIn("8 missing", self.verify()[2])
        self.refused("missing", "there is no")

    def test_one_run_is_missing(self) -> None:
        self.copy()
        shutil.rmtree(self.one("vote"))
        self.refused("missing", "there is no vote")

    def test_the_control_needs_its_run(self) -> None:
        self.copy()
        shutil.rmtree(self.one("pay-before"))
        self.refused("could not run", "needs the run above")

    def test_a_run_that_is_not_on_the_list(self) -> None:
        self.copy()
        shutil.copytree(self.one("vote"), self.folder / "new-0101-000000")
        self.refused("not supported", "not on the list")


class Damaged(Folders):
    """Damage in one short run."""

    def setUp(self) -> None:
        super().setUp()
        self.copy("upgrade-now")
        self.run_folder = self.one("upgrade-now")

    def invalid(self, why: str) -> None:
        self.refused("invalid", why, "upgrade-now")

    def about(self, **more: object) -> None:
        file = self.run_folder / "about.json"
        file.write_text(json.dumps(json.loads(file.read_text()) | more))

    def change(self, statement: str) -> None:
        with closing(sqlite3.connect(self.run_folder / "run.db")) as db, db:
            db.execute(statement)

    def test_a_file_is_missing(self) -> None:
        for name in ("steps.json", "run.db", "about.json"):  # in this order each missing file is noticed before the last one
            (self.run_folder / name).unlink()
            with self.subTest(name):
                self.invalid(name)

    def test_about_json_says_something_else(self) -> None:
        self.about(failed_to_run=True)
        self.invalid("did not finish")
        self.about(failed_to_run=False, program="vote")
        self.invalid("another mission")
        for text in ("{", "[]", "{}"):
            (self.run_folder / "about.json").write_text(text)
            with self.subTest(text):
                self.invalid("about.json cannot be read")

    def test_half_a_run(self) -> None:
        self.change("UPDATE worlds SET state = 'planned' WHERE rowid > 28")
        self.invalid("only 27 of 53")
        self.change("DELETE FROM worlds WHERE state = 'planned'")
        self.invalid("only 27 of 53")

    def test_more_steps_than_futures(self) -> None:
        steps = self.run_folder / "steps.json"
        steps.write_text(json.dumps([*json.loads(steps.read_text()), "one more"]))
        self.invalid("needs 54")

    def test_a_damaged_database(self) -> None:
        file = self.run_folder / "run.db"
        whole = file.read_bytes()
        for name, damaged in (("empty", b""), ("text", b"not a database" * 99), ("half", whole[:len(whole) // 2]),
                              ("a page", whole[:4096] + b"\x5a" * 4096 + whole[8192:])):
            file.write_bytes(damaged)
            with self.subTest(name):
                self.invalid("run.db")

    def test_a_chance_was_changed(self) -> None:
        self.change("UPDATE worlds SET p = '1/2' WHERE answer = '7'")
        code, text, _ = self.verify("upgrade-now")
        self.assertEqual(code, 1, text)
        self.assertIn("DISAGREED", text)

    def test_what_nobody_expected_is_not_fine(self) -> None:
        for name in ("run", "totals"):
            with self.subTest(name), unittest.mock.patch.object(verify, name, side_effect=RuntimeError("surprise")):
                self.refused("could not run", "surprise", "upgrade-now")


class Rewritten(Folders):
    """A run that agrees with itself, and is not what was recorded."""

    def setUp(self) -> None:
        super().setUp()
        self.copy("upgrade-before", "nvidia", "vote", "chip")

    def found(self, program: str, why: str) -> None:
        """The check of this mission must end with 1, and name what disagrees."""
        code, text, last = self.verify(program)
        self.assertEqual(code, 1, text)
        self.assertRegex(text, f"(?m)^DISAGREED  .*{why}")
        self.assertNotIn("agree.", last)

    def change(self, program: str, statement: str) -> None:
        with closing(sqlite3.connect(self.one(program) / "run.db")) as db, db:
            self.assertGreater(db.execute(statement).rowcount, 0)

    def test_every_failure_is_said_to_have_passed(self) -> None:
        for program in ("upgrade-before", "nvidia", "vote"):
            with self.subTest(program):
                self.change(program, "UPDATE worlds SET state = 'passed' WHERE state = 'failed'")
                self.found(program, "run.db was changed")

    def test_one_verdict_or_one_note(self) -> None:
        self.change("chip", "UPDATE worlds SET state = 'failed' WHERE name = (SELECT name FROM worlds WHERE state = 'passed')")
        self.found("chip", "run.db was changed")
        self.change("vote", "UPDATE worlds SET note = 'a lie' WHERE state = 'failed'")
        self.found("vote", "run.db was changed")

    def test_what_the_page_shows_beside_the_ledger(self) -> None:
        run = self.one("upgrade-before")
        (run / "steps.json").write_text(json.dumps(json.loads((run / "steps.json").read_text())[::-1]))
        (run / "inside.json").unlink()
        (run / "more.txt").write_text("more")
        self.found("upgrade-before", "inside.json is missing.*more.txt was not published.*steps.json was changed")

    def test_a_list_that_was_rewritten_too_still_disagrees_with_plain_linux(self) -> None:
        self.change("upgrade-before", "UPDATE worlds SET state = 'passed' WHERE state = 'failed'")
        with unittest.mock.patch.object(published, "changed", lambda _: []):
            self.found("upgrade-before", "root:30 is recorded as passed, and it did so in 25 of 2403 runs")

    def test_the_release_decisions(self) -> None:
        forged = self.folder.parent / "released.json"
        forged.write_text("{}")
        with unittest.mock.patch.object(published, "RELEASED", forged):
            self.found("vote", "not the one that was published: released.json")

    def test_the_runs_on_plain_linux_are_on_the_list_too(self) -> None:
        """The page shows their counts, and a recorded run is held against them."""
        for number in range(1, len(published.beside())):
            real = published.beside()
            forged = self.folder.parent / real[number].name
            forged.write_bytes(real[number].read_bytes() + b"\n")
            real[number] = forged
            with self.subTest(forged.name), unittest.mock.patch.object(published, "beside", lambda: real):
                self.found("vote", f"not the one that was published: {forged.name}")
                forged.unlink()
                self.found("vote", f"not the one that was published: {forged.name}")

    def test_an_upgrade_without_a_second_run_is_not_fine(self) -> None:
        run = self.one("upgrade-before")
        with unittest.mock.patch.object(published, "changed", lambda _: []):
            known = published.again(run.name)
            with unittest.mock.patch.object(published, "again", lambda _: {n: c for n, c in known.items() if n != "7"}):
                self.found("upgrade-before", "root:7 has no second run")
            run.rename(run.with_name("upgrade-before-0102-000000"))
            self.found("upgrade-before", "no second run on plain Linux")

    def test_a_vote_is_worked_out_again(self) -> None:
        for state, other in (("failed", "passed"), ("passed", "failed")):
            self.change("vote", f"UPDATE worlds SET state = '{other}' WHERE name = (SELECT name FROM worlds WHERE state = '{state}')")
            with self.subTest(state), unittest.mock.patch.object(published, "changed", lambda _: []):
                self.found("vote", "these flips give the other verdict")

    def test_what_a_mac_leaves_in_a_folder_is_no_change(self) -> None:
        for name in (".DS_Store", "._run.db"):
            (self.one("vote") / name).write_text("x")
        self.assertEqual(self.verify("vote")[0], 0)

    def test_the_list_has_every_file_of_every_wanted_run(self) -> None:
        runs = [run for run in RECORDED.iterdir() if run.is_dir()]
        self.assertEqual({name.partition("/")[0] for name in published.listed()} - {path.name for path in published.beside()}, {run.name for run in runs})
        self.assertEqual(published.beside_changed(), [])
        for run in runs:
            self.assertEqual(published.changed(run), [])
        for run, futures in zip(published.AGAIN, (95, 53)):
            self.assertEqual(len(published.again(run)), futures)


class Control(unittest.TestCase):
    """Steps 3 and 4 with the real checker and the real shop, on three futures of the real run."""

    @classmethod
    def setUpClass(cls) -> None:
        temporary = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temporary.cleanup)
        cls.work = Path(temporary.name)
        [recorded] = RECORDED.glob("pay-before-*")
        verify.ended(recorded, cls.work)
        cls.records = cls.work / "few.worlds"
        cls.records.write_text("\n".join(cls.few(verify.export(recorded, cls.work))) + "\n")

    @staticmethod
    def few(records: Path) -> list[str]:
        """A passed future, two failed ones, and all that came before them."""
        worlds = {world["world"]: world for world in map(json.loads, records.read_text().splitlines())}
        ended = [world for world in worlds.values() if world["state"] in ENDED]
        chosen = [next(w for w in ended if w["state"] == "passed"), *[w for w in ended if w["state"] == "failed"][:2]]
        kept = set()
        for world in chosen:
            while world:
                kept.add(world["world"])
                world = worlds.get(world["parent"])
        return [json.dumps(world) for name, world in worlds.items() if name in kept]

    def program(self, name: str, text: str) -> None:
        """Puts this program in the place of the shop, or of its chances."""
        file = self.work / f"{name}.py"
        file.write_text(text)
        self.put(name, str(file))

    def put(self, name: str, value: object) -> None:
        patch = unittest.mock.patch.object(verify, name, value)
        patch.start()
        self.addCleanup(patch.stop)

    def not_found(self, why: str) -> None:
        """Step 4 must say that it could not run. It may not say that the checker missed the change."""
        with self.assertRaisesRegex(verify.Problem, why) as caught:
            verify.control(self.records, self.work)
        self.assertIs(type(caught.exception), verify.Problem)

    def test_unchanged_records_agree_and_a_changed_one_is_found(self) -> None:
        self.assertEqual(verify.repeat(self.records, "before", self.work), 3)
        self.assertIn("only it: root:", verify.control(self.records, self.work))

    def test_the_program_is_missing(self) -> None:
        self.put("SHOP", "demo/pay/none.py")
        self.not_found("stopped without a verdict")
        with self.assertRaises(verify.Problem) as caught:
            verify.repeat(self.records, "before", self.work)
        self.assertEqual(caught.exception.word, "could not run")

    def test_the_program_gives_no_answer(self) -> None:
        for text, why in (("", "without a verdict"), ("raise RuntimeError('surprise')", "without a verdict"),
                          ("print('hello')", "not JSON")):
            with self.subTest(text):
                self.program("SHOP", text)
                self.not_found(why)

    def test_the_time_limit(self) -> None:
        self.put("SECONDS", 0.5)
        self.program("SHOP", "import time; time.sleep(60)")
        self.not_found("no verdict within 0.5 seconds")

    def test_other_chances(self) -> None:
        self.program("MODELS", """print('{"request_lost": ["1/7"], "killed": ["1/1000"], "answer_lost": ["1/100"]}')""")
        self.not_found("should be")
        self.program("MODELS", "print('{}')")
        self.not_found("was not given")
        self.program("MODELS", "raise SystemExit(1)")
        self.not_found("chances cannot be made")

    def test_another_future_differs_too(self) -> None:
        more = verify.change_one(self.records, self.work).rename(self.work / "more.worlds")
        with self.assertRaisesRegex(verify.Problem, "not only to the changed future"):
            verify.control(more, self.work)

    def test_a_checker_that_finds_nothing(self) -> None:
        with unittest.mock.patch.object(verify, "run_again", lambda *_: {"ok": True, "repeated": 3}), \
                self.assertRaisesRegex(verify.Disagreed, "did not find it"):
            verify.control(self.records, self.work)

    def test_a_checker_that_breaks(self) -> None:
        real = verify.run
        for code, said in ((0, ""), (1, ""), (1, '{"ok": true}'), (-9, "{}")):
            def broken(*words: object, **more: str) -> object:
                return type("Done", (), {"returncode": code, "stdout": said, "stderr": "Traceback"}) \
                    if "checker" in words else real(*words, **more)
            with self.subTest(code=code, said=said), unittest.mock.patch.object(verify, "run", broken):
                self.not_found("gave no answer")


if __name__ == "__main__":
    unittest.main()
