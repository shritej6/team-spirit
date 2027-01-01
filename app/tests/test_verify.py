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


if __name__ == "__main__":
    unittest.main()
