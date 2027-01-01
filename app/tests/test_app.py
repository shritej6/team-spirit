"""The app against a small ledger made here: python3 -m unittest discover -t . -s app/tests"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from contextlib import closing
from pathlib import Path

from app.__main__ import App
from app.runs import NotAllowed, Runs

WORLDS = [("root", None, "", "1", 1.0, "1", "split", ""),
          ("root:0", "root", "0", "3/4", 0.75, "3/4", "passed", "fine"),
          ("root:1", "root", "1", "1/8", 0.125, "1/8", "failed", "wrong"),
          ("root:2", "root", "2", "1/8", 0.125, "1/8", "silent", "")]


def make_run(folder: Path, name: str = "one") -> Path:
    run = folder / name
    run.mkdir(parents=True)
    with closing(sqlite3.connect(run / "run.db")) as db, db:
        db.execute("CREATE TABLE worlds (name, parent, answer, p, chance, weight, state, note)")
        db.execute("CREATE TABLE machines (machine, world)")
        db.execute("CREATE TABLE splits (world, question)")
        db.executemany("INSERT INTO worlds VALUES (?,?,?,?,?,?,?,?)", WORLDS)
        db.executemany("INSERT INTO machines VALUES (?,?)",
                       [("m1", "root:0"), ("m2", "root:1"), ("m3", "root:1")])
        db.execute("INSERT INTO splits VALUES ('root', '{\"kind\": \"measure\"}')")
    (run / "about.json").write_text(json.dumps({"title": "T", "began": 1, "failed_to_run": False}))
    (run / "places.json").write_text(json.dumps({"m1": "a", "m2": "a", "m3": "b"}))
    return run


class Case(unittest.TestCase):
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)
        self.run_folder = make_run(self.folder)


class Reading(Case):
    def test_an_unknown_world_is_never_counted_as_passed(self) -> None:
        shown = Runs(self.folder, None).show("one")
        self.assertEqual(shown["exact"], {"failed": "1/8", "passed": "3/4", "unknown": "1/8"})

    def test_a_world_started_again_is_on_the_server_that_ended_it(self) -> None:
        worlds = {world["name"]: world for world in Runs(self.folder, None).show("one")["worlds"]}
        self.assertEqual((worlds["root:1"]["server"], worlds["root:1"]["tries"]), ("b", 2))
        self.assertEqual((worlds["root:2"]["server"], worlds["root:2"]["tries"]), (None, 0))

    def test_the_ledger_is_not_changed_and_gets_no_side_files(self) -> None:
        before = hashlib.sha256((self.run_folder / "run.db").read_bytes()).digest()
        names = sorted(path.name for path in self.run_folder.iterdir())
        Runs(self.folder, None).show("one")
        self.assertEqual(hashlib.sha256((self.run_folder / "run.db").read_bytes()).digest(), before)
        self.assertEqual(sorted(path.name for path in self.run_folder.iterdir()), names)

    def test_the_checker_agrees_only_after_a_run_that_ended_well(self) -> None:
        for about, agrees in (({}, False), ({"failed_to_run": True}, False), ({"failed_to_run": False}, True)):
            (self.run_folder / "about.json").write_text(json.dumps({"title": "T", "began": 1} | about))
            self.assertIs(Runs(self.folder, None).show("one")["checked"], agrees)

    def test_a_name_cannot_lead_out_of_the_folder(self) -> None:
        for name in ("../one", "", "/etc", "one/../one", "none"):
            with self.assertRaises(NotAllowed):
                Runs(self.folder, None).show(name)


class Serving(Case):
    def setUp(self) -> None:
        super().setUp()
        self.app = App(0, Runs(self.folder, None))
        threading.Thread(target=self.app.serve_forever, daemon=True).start()
        self.addCleanup(self.app.server_close)
        self.addCleanup(self.app.shutdown)

    def ask(self, path: str, body: bytes | None = None, **headers: str) -> tuple[int, str]:
        address = f"http://127.0.0.1:{self.app.server_address[1]}{path}"
        named = {name.replace("_", "-"): value for name, value in headers.items()}
        try:
            with urllib.request.urlopen(urllib.request.Request(address, body, named), timeout=5) as reply:
                return reply.status, reply.read().decode()
        except urllib.error.HTTPError as error:
            with error:
                return error.code, error.read().decode()

    def test_the_page_and_its_parts_are_served(self) -> None:
        for path in ("/", "/app.js", "/draw.js", "/closing.js", "/style.css", "/api/runs", "/api/runs/one"):
            self.assertEqual(self.ask(path)[0], 200, path)
        self.assertEqual(self.ask("/../runs.py")[0], 404)

    def test_another_site_cannot_read_or_start(self) -> None:
        self.assertEqual(self.ask("/api/runs", Host="evil.example")[0], 403)
        self.assertEqual(self.ask("/api/runs", b"{}")[0], 403)
        self.assertEqual(self.ask("/api/runs", b"{}", X_Key="guess")[0], 403)

    def test_a_replay_only_app_starts_nothing(self) -> None:
        body = json.dumps({"program": "teleport", "worlds": 1, "parallel": 1}).encode()
        status, said = self.ask("/api/runs", body, X_Key=self.app.key)
        self.assertEqual(status, 400)
        self.assertIn("--driver", said)


if __name__ == "__main__":
    unittest.main()
