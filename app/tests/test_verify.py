"""./run verify never says "fine" when it does not know: python3 -m unittest discover -t . -s app/tests"""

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

from app import verify
from app.cluster import ROOT
from app.record import ENDED

RECORDED = ROOT / "results/app"


class Folders(unittest.TestCase):
    """Copies of the real runs, with something wrong. The shop does not run again
    here, which takes a minute and `./run verify` itself does in CI."""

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
        [path] = self.folder.glob(f"{program}-[0-9]*")
        return path

    def verify(self, *only: str) -> tuple[int, str, str]:
        """Exit code, all that was printed, and its last line."""
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = verify.main(self.folder, list(only))
        return code, out.getvalue(), out.getvalue().splitlines()[-1]

    def refused(self, word: str, why: str, *only: str) -> None:
        code, text, last = self.verify(*only)
        self.assertEqual(code, 2, text)
        self.assertRegex(text, f"(?m)^{word.upper()}  .*{why}")
        self.assertIn(word, last)
        self.assertNotIn("agree", last)


class Whole(Folders):
    def test_the_real_eight_are_complete(self) -> None:
        self.copy()
        code, text, last = self.verify()
        self.assertEqual((code, text.count("\nok  ")), (0, 8 + 3 + 1), text)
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
    """One short run of each kind is enough, and quick."""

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
        for name in ("steps.json", "run.db", "about.json"):  # the one checked last goes first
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


class Control(unittest.TestCase):
    """Step 3 with the real checker and the real shop, on three futures of the real run."""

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
        """Neither "found", nor "not found": the control could not run."""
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
