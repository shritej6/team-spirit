"""The app against a small ledger made here: python3 -m unittest discover -t . -s app/tests"""

from __future__ import annotations

import base64
import gzip
import hashlib
import json
import os
import shutil
import sqlite3
import subprocess
import tempfile
import threading
import unittest
import unittest.mock
import urllib.error
import urllib.request
from contextlib import closing
from pathlib import Path

from app.__main__ import App
from app import released
from app.cluster import ROOT
from app.export import answers, page
from app.keep import keep
from app.programs import PROGRAMS
from app.runs import RECORDED, NotAllowed, Runs
from app.verify import change_one, totals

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


class Keeping(Case):
    """A run of a test script, as scripts/explore.sh leaves it."""

    def setUp(self) -> None:
        super().setUp()
        self.result = self.folder / "work/chip"
        self.result.parent.mkdir()
        (self.run_folder / "run.db").rename(self.result.with_suffix(".db"))
        self.result.with_suffix(".began").write_text("1000")
        self.result.with_suffix(".checked").write_text("{}")

    def test_a_kept_run_is_shown_with_the_same_numbers(self) -> None:
        kept = keep(self.result, "chip", self.folder / "kept", 4, "Of one recording.")
        shown = Runs(self.folder / "kept", None).show(kept.name)
        self.assertEqual(shown["exact"], {"failed": "1/8", "passed": "3/4", "unknown": "1/8"})
        self.assertTrue(shown["checked"])
        self.assertEqual((shown["about"]["worlds"], shown["about"]["began"]), (3, 1000))
        self.assertTrue(shown["about"]["question"].endswith("correction? Of one recording."))

    def test_a_run_that_the_checker_refused_is_not_kept(self) -> None:
        for spoil in (lambda path: path.write_text(""), Path.unlink):
            spoil(self.result.with_suffix(".checked"))
            with self.assertRaises(SystemExit):
                keep(self.result, "chip", self.folder / "kept", 4)
        self.assertFalse((self.folder / "kept").exists())

    def test_a_program_that_is_only_recorded_cannot_be_started(self) -> None:
        for name in (name for name, program in PROGRAMS.items() if program.recorded):
            with self.assertRaisesRegex(NotAllowed, "no such program"):
                Runs(self.folder, Path("qpu.ko")).start(name, 1, 1)


class Published(unittest.TestCase):
    """The recorded quantum runs against the results that were published before."""

    def show(self, program: str) -> dict:
        [run] = (ROOT / "results/app").glob(f"{program}-[0-9]*")
        shown = Runs(run.parent, None).show(run.name)
        self.assertTrue(shown["checked"])
        return shown

    def test_nvidias_fault_has_the_published_range(self) -> None:
        found = json.loads((ROOT / "results/cudaq-qec-1010-virtax.json").read_text())["results"]
        [known] = [one["clear_corrections"] for one in found if one["chance_of_each_error"] == "1/10000"]
        shown = self.show("nvidia")
        self.assertEqual(shown["counts"], known["worlds"])
        self.assertAlmostEqual(shown["failed"], known["wrong_at_least"], 15)
        self.assertAlmostEqual(shown["failed"] + shown["unknown"], known["wrong_at_most"], 15)

    def test_each_payment_says_that_its_chances_are_assumed(self) -> None:
        runs = [run.name for run in RECORDED.glob("pay-*")]
        self.assertEqual(len(runs), 3)
        for name in runs:
            self.assertIn("are assumed", Runs(RECORDED, None).show(name)["about"]["caution"])

    def test_googles_data_has_the_published_rate_with_nothing_unknown(self) -> None:
        known = json.loads((ROOT / "results/chip-virtax.json").read_text())
        shown = self.show("chip")
        self.assertEqual((shown["exact"]["failed"], shown["exact"]["unknown"], shown["counts"]),
                         (known["wrong_by_published_answers"], "0", known["worlds"]))


class OneFile(Case):
    """The page that needs no server."""

    def setUp(self) -> None:
        super().setUp()
        about = self.run_folder / "about.json"
        about.write_text(json.dumps(json.loads(about.read_text()) | {"program": "vote"}))

    def recorded(self) -> dict:
        html = page(Runs(self.folder, None))
        self.assertNotIn('src="/', html)
        self.assertNotIn('href="/', html)
        packed = html.partition('id="recorded">')[2].partition("<")[0]
        return json.loads(gzip.decompress(base64.b64decode(packed)))

    def test_it_holds_what_the_app_would_answer(self) -> None:
        found = self.recorded()
        self.assertFalse(found["/api/runs"]["can_start"])
        self.assertEqual(found["/api/runs/one"]["exact"], {"failed": "1/8", "passed": "3/4", "unknown": "1/8"})

    def test_what_a_failed_machine_said_is_shown_when_it_is_gone(self) -> None:
        (self.run_folder / "inside.json").write_text(json.dumps({"root:1": {"Log?": "wrong"}}))
        worlds = {world["name"]: world for world in self.recorded()["/api/runs/one"]["worlds"]}
        self.assertEqual((worlds["root:1"]["seen"], worlds["root:1"]["kept"]), ({"Log?": "wrong"}, False))
        self.assertNotIn("seen", worlds["root:0"])


class Order(unittest.TestCase):
    """The page tells one story first: the upgrade of the web server."""

    def test_the_story_comes_first_and_is_marked(self) -> None:
        found = answers(Runs(RECORDED, None))["/api/runs"]["runs"]
        self.assertEqual([run["name"].rpartition("-0101-")[0] for run in found],
                         ["upgrade-before", "upgrade-now", "vote", "nvidia", "chip", "pay-before", "pay-usual", "pay-now"])
        self.assertEqual([run["main"] for run in found], [True] * 2 + [False] * 6)


class Verifying(Case):
    """./run verify, on records made here."""

    def test_a_ledger_that_does_not_add_up_is_refused(self) -> None:
        records = self.folder / "records"
        good = [{"world": "root", "parent": None, "answer": None, "p": "1", "state": "running", "note": ""},
                {"world": "root:0", "parent": "root", "answer": "0", "p": "3/4", "state": "passed", "note": ""},
                {"world": "root:1", "parent": "root", "answer": "1", "p": "1/8", "state": "failed", "note": ""}]
        records.write_text("\n".join(map(json.dumps, good)))
        self.assertIsNone(totals(records, self.run_folder))
        records.write_text("\n".join(map(json.dumps, good[:2])))
        self.assertIn("other numbers", totals(records, self.run_folder))
        good[1]["p"] = "1"
        records.write_text("\n".join(map(json.dumps, good)))
        self.assertTrue(totals(records, self.run_folder))

    def test_only_one_failed_result_is_changed(self) -> None:
        records = self.folder / "records"
        records.write_text('{"state": "passed"}\n{"state": "failed"}\n{"state": "failed"}\n')
        changed = [json.loads(line)["state"] for line in change_one(records, self.folder).read_text().splitlines()]
        self.assertEqual(changed, ["passed", "passed", "failed"])


class Served(Case):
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


class Serving(Served):
    def test_the_page_and_its_parts_are_served(self) -> None:
        for path in ("/", "/app.js", "/draw.js", "/closing.js", "/terminal.js", "/style.css", "/api/runs", "/api/runs/one"):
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


VX = """#!/bin/sh
case "$1 $2" in
"node list") echo '{"members": [{"kind": "worker", "name": "b", "at": "10.0.0.2", "health": "dead"}]}' ;;
"machine list") echo '{"machines": [{"id": "m3", "name": "kept-1", "phase": "running", "on": "b"},
                                    {"id": "m1", "name": "kept-2", "phase": "running", "on": "a"}]}' ;;
"machine exec") while [ "$1" != -- ]; do shift; done; shift; exec "$@" ;;
esac
"""


class Inside(Served):
    """With a cluster, which is played by a small script."""

    def setUp(self) -> None:
        super().setUp()
        tools = self.folder / "tools"
        tools.mkdir()
        (tools / "vx").write_text(VX)
        (tools / "vx").chmod(0o755)
        path = unittest.mock.patch.dict(os.environ, {"PATH": f"{tools}:{os.environ['PATH']}"})
        path.start()
        self.addCleanup(path.stop)
        self.app.runs = Runs(self.folder, Path("qpu.ko"), "b")

    def run_in(self, world: str, command: str, folder: str = "/") -> tuple[int, dict]:
        body = json.dumps({"run": "one", "world": world, "command": command, "folder": folder}).encode()
        status, said = self.ask("/api/inside", body, X_Key=self.app.key)
        return status, json.loads(said)

    def test_a_command_runs_in_a_failed_machine_and_keeps_its_folder(self) -> None:
        self.assertEqual(self.run_in("root:1", "cd /usr; echo it\\'s; exit 3")[1]["output"], "it's\n")
        status, said = self.run_in("root:1", "cd bin; echo here; false", "/usr")
        self.assertEqual((status, said), (200, {"output": "here\n", "code": 1, "folder": "/usr/bin"}))

    def test_only_a_failed_machine_that_was_kept_can_be_entered(self) -> None:
        for world in ("root:0", "root:2", "root", "none"):
            self.assertEqual(self.run_in(world, "true")[0], 400, world)
        self.app.runs = Runs(self.folder, None)
        self.assertEqual(self.run_in("root:1", "true")[0], 400)

    def test_a_server_that_is_gone_is_shown_so(self) -> None:
        self.assertEqual(json.loads(self.ask("/api/servers")[1]), [{"name": "b", "health": "dead", "address": "10.0.0.2"}])

    def test_power_is_cut_once_and_only_in_a_run(self) -> None:
        cut = lambda: self.ask("/api/cut", b"{}", X_Key=self.app.key)[0]
        self.assertEqual(cut(), 400)
        with (unittest.mock.patch.object(Runs, "active", return_value="one"),
              unittest.mock.patch("app.cluster.cut_power") as power):
            self.assertEqual((cut(), cut()), (200, 400))
        power.assert_called_once_with("10.0.0.2")
        self.assertEqual(Runs(self.folder, None).show("one")["about"]["cut"]["order"], 3)


class Released(unittest.TestCase):
    """The page must not keep a decision that is no longer true."""

    def test_deciding_again_gives_the_same(self):
        for mission, (_, _, commit) in released.PACKAGES.items():
            if subprocess.run(["git", "cat-file", "-e", commit], cwd=ROOT, capture_output=True).returncode:
                self.skipTest(f"commit {commit} is not in this copy of the repository")
            self.assertEqual(released.decided(mission), released.read()[mission], "run python3 -m app.released")

    def test_only_a_recorded_run_has_one(self):
        runs = Runs(RECORDED, None)
        decisions = {one["name"].split("-0")[0]: runs.show(one["name"]).get("released", {}).get("decision") for one in runs.names()}
        self.assertEqual((decisions["upgrade-before"], decisions["upgrade-now"], decisions["vote"]), ("BLOCK", "PASS", None))
        with tempfile.TemporaryDirectory() as folder:
            name = next(one["name"] for one in runs.names() if one["name"].startswith("upgrade-now"))
            shutil.copytree(RECORDED / name, Path(folder) / name)
            self.assertNotIn("released", Runs(Path(folder), None).show(name))


if __name__ == "__main__":
    unittest.main()
