"""The app and its server, the exported file, the kept runs and the release decisions, mostly on a
small ledger made here: python3 -m unittest discover -t . -s app/tests"""

from __future__ import annotations

import base64
import contextlib
import gzip
import hashlib
import io
import json
import os
import shutil
import socket
import sqlite3
import subprocess
import sys
import tempfile
import threading
import unittest
import unittest.mock
import urllib.error
import urllib.request
from contextlib import closing
from pathlib import Path

from app.__main__ import App
from app import published, released
from app.cluster import ROOT
from app.export import answers, main as export, page
from app.keep import keep
from app.programs import PROGRAMS
from app.runs import RECORDED, NotAllowed, Runs
from app.verify import change_one, totals
from evidence.pack import code_ids

# One question with three answers: one passed, one failed, and one gave no verdict.
WORLDS = [("root", None, "", "1", 1.0, "1", "split", ""),
          ("root:0", "root", "0", "3/4", 0.75, "3/4", "passed", "fine"),
          ("root:1", "root", "1", "1/8", 0.125, "1/8", "failed", "wrong"),
          ("root:2", "root", "2", "1/8", 0.125, "1/8", "silent", "")]


def make_run(folder: Path, name: str = "one") -> Path:
    """A recorded run with the ledger of WORLDS, as an older engine wrote it. root:1 began on server
    a and ended on server b."""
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
        with closing(sqlite3.connect(self.result.with_suffix(".db"))) as ledger:
            ledger.execute("PRAGMA journal_mode = WAL")      # as the engine has it
        kept = keep(self.result, "chip", self.folder / "kept", 4, "Of one recording.")
        shown = Runs(self.folder / "kept", None).show(kept.name)
        self.assertEqual(shown["exact"], {"failed": "1/8", "passed": "3/4", "unknown": "1/8"})
        self.assertTrue(shown["checked"])
        self.assertEqual((shown["about"]["worlds"], shown["about"]["began"]), (3, 1000))
        self.assertTrue(shown["about"]["question"].endswith("correction? Of one recording."))
        # Bytes 18 and 19 of an SQLite file are its mode. 2 is WAL, in which a reader makes files beside it.
        self.assertEqual((kept / "run.db").read_bytes()[18:20], b"\1\1")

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


    def test_the_command_writes_it_and_says_when_it_cannot(self) -> None:
        file = self.folder / "new/page.html"
        with (unittest.mock.patch("app.export.page", return_value="whole") as made,
              unittest.mock.patch("app.export.webbrowser.open", return_value=True) as opened,
              contextlib.redirect_stdout(io.StringIO())):
            export(str(file))
            self.assertEqual((file.read_text(), opened.called), ("whole", False))
            export(str(file), "--open")
            opened.assert_called_once_with(file.resolve().as_uri())
            with self.assertRaisesRegex(SystemExit, "cannot be written"):
                export(str(self.folder))
            made.side_effect = ValueError("bad")
            with self.assertRaisesRegex(SystemExit, "damaged, so no page was made: bad"):
                export(str(file))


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

    def test_a_run_that_was_never_published_says_so(self) -> None:
        known = self.folder / "app.sha256"
        known.write_text("00  another/run.db\n")
        with unittest.mock.patch.object(published, "LIST", known):
            self.assertEqual(published.changed(self.run_folder), ["one is not in app.sha256"])

    def test_only_one_failed_result_is_changed(self) -> None:
        records = self.folder / "records"
        records.write_text('{"state": "passed"}\n{"state": "failed"}\n{"state": "failed"}\n')
        changed = [json.loads(line)["state"] for line in change_one(records, self.folder).read_text().splitlines()]
        self.assertEqual(changed, ["passed", "passed", "failed"])


class Served(Case):
    """The app on a free port of this computer, and a way to ask it."""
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
            with urllib.request.urlopen(urllib.request.Request(address, body, named), timeout=30) as reply:
                return reply.status, reply.read().decode()
        except urllib.error.HTTPError as error:
            with error:
                return error.code, error.read().decode()


class DamagedRuns(Served):
    """One damaged run is named, and the others are still there."""

    def test_the_list_leaves_out_only_the_damaged_one(self) -> None:
        make_run(self.folder, "good"), make_run(self.folder, "bad")
        for text in ("{", "[]", "{}"):
            (self.folder / "bad/about.json").write_text(text)
            with self.subTest(text), self.assertLogs("app", "ERROR"):
                code, said = self.ask("/api/runs")
                self.assertEqual(code, 200)
                self.assertNotIn("bad", [run["name"] for run in json.loads(said)["runs"]])
                self.assertIn("good", [run["name"] for run in json.loads(said)["runs"]])

    def test_a_damaged_ledger_gets_an_answer(self) -> None:
        ledger = make_run(self.folder, "bad") / "run.db"
        ledger.write_bytes(ledger.read_bytes()[:3000])
        with self.assertLogs("app", "ERROR"):
            code, said = self.ask("/api/runs/bad")
        self.assertEqual(code, 500)
        self.assertIn("this run is damaged", said)

    def test_a_busy_port_and_a_wrong_driver_are_said_plainly(self) -> None:
        for words, why in ((["--port", str(self.app.server_address[1])], "Choose another with --port"),
                           (["--driver", "/no/qpu.ko"], "there is no driver at /no/qpu.ko")):
            done = subprocess.run([sys.executable, "-m", "app", "--runs", str(self.folder), *words],
                                  cwd=ROOT, capture_output=True, text=True, timeout=60)
            with self.subTest(words):
                self.assertEqual(done.returncode, 2)
                self.assertIn(why, done.stderr)
                self.assertNotIn("Traceback", done.stderr)


class Serving(Served):
    def test_the_page_and_its_parts_are_served(self) -> None:
        for path in ("/", "/app.js", "/draw.js", "/closing.js", "/terminal.js", "/style.css", "/api/runs", "/api/runs/one"):
            self.assertEqual(self.ask(path)[0], 200, path)
        self.assertEqual(self.ask("/../runs.py")[0], 404)

    def test_another_site_cannot_read_or_start(self) -> None:
        self.assertEqual(self.ask("/api/runs", Host="evil.example")[0], 403)
        self.assertEqual(self.ask("/api/runs", b"{}")[0], 403)
        self.assertEqual(self.ask("/api/runs", b"{}", X_Key="guess")[0], 403)
        self.assertEqual(self.ask("/api/runs", b"{}", X_Key="gu\xe9ss")[0], 403)

    def test_a_refused_request_gets_the_refusal_and_nothing_after_it(self) -> None:
        for first in ("GET / HTTP/1.0", "GET /api/runs HTTP/1.0", f"POST /api/cut HTTP/1.0\r\nX-Key: {self.app.key}"):
            with socket.create_connection(self.app.server_address, timeout=30) as asked:
                asked.sendall(f"{first}\r\nHost: evil.example\r\n\r\n".encode())
                said = b"".join(iter(lambda: asked.recv(65536), b"")).decode()
            self.assertIn(" 403 ", said.partition("\r\n")[0])
            self.assertEqual(said.partition("\r\n\r\n")[2], '{"error": "wrong host"}', first)

    def test_only_what_the_page_can_ask_for_is_answered(self) -> None:
        for body in (None, b"{}"):
            self.assertEqual(self.ask("/api/other", body, X_Key=self.app.key)[0], 404)
        for body in (b"", b"no JSON", b"{}", b'{"program": "vote", "worlds": "many", "parallel": 1}', b" " * 4097):
            status, said = self.ask("/api/runs", body, X_Key=self.app.key)
            self.assertEqual((status, json.loads(said)["error"]), (400, "the request cannot be read"))

    def test_a_replay_only_app_starts_nothing(self) -> None:
        body = json.dumps({"program": "teleport", "worlds": 1, "parallel": 1}).encode()
        status, said = self.ask("/api/runs", body, X_Key=self.app.key)
        self.assertEqual(status, 400)
        self.assertIn("--driver", said)


# Plays `vx`: it lists one server and two kept machines, and runs a machine's command here.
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
    """The page may not keep a release decision that is no longer true, and it must say when a
    decision is of another run."""

    def copied(self, program: str, tested: dict | None) -> Path:
        """A recorded run as if the app made it, with a build that noted `tested` as its code."""
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        source = next(RECORDED.glob(f"{program}-0*"))
        run = Path(shutil.copytree(source, Path(folder.name) / source.name))
        (run / "about.json").write_text(json.dumps(json.loads((run / "about.json").read_text()) | {"tested": tested}))
        (run / "models.json").write_text(json.dumps({"kill": {"one_of": [f"1/{n}"] * n}})
                                         if (n := len(json.loads((run / "steps.json").read_text())) + 1) else "")
        return run

    def code(self, commit: str) -> dict:
        """The code of a commit by Git's ids. Skips the test when this copy of the repository lacks it."""
        if subprocess.run(["git", "cat-file", "-e", commit], cwd=ROOT, capture_output=True).returncode:
            self.skipTest(f"commit {commit} is not in this copy of the repository")
        return {"commit": commit, "code": code_ids(commit, json.loads((ROOT / "release/upgrade.json").read_text())["code"])}

    def test_deciding_again_gives_the_same(self):
        for _, _, commit in released.PACKAGES.values():
            self.code(commit)
        self.assertEqual(released.recorded(), released.read(), "run python3 -m app.released")

    def test_a_run_that_did_not_note_its_code_is_review_beside_the_decision_of_another_run(self):
        runs = Runs(RECORDED, None)
        for program, other in (("upgrade-before", "BLOCK"), ("upgrade-now", "PASS")):
            made = runs.show(next(RECORDED.glob(f"{program}-0*")).name)["release"]
            self.assertEqual((made["own"]["decision"], made["reference"]["decision"]), ("REVIEW", other))
            self.assertNotEqual(made["own"]["evidence"], made["reference"]["evidence"])
        self.assertIsNone(runs.show(next(RECORDED.glob("vote-0*")).name)["release"])

    def test_a_run_of_known_code_is_decided_from_its_own_evidence(self):
        older = self.code(released.PACKAGES["upgrade-before"][2])
        now = self.code(subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip())
        self.assertEqual(released.own(self.copied("upgrade-before", older))["decision"], "BLOCK")
        made = released.own(self.copied("upgrade-now", now))
        self.assertEqual((made["decision"], made["level"], made["commit"]), ("PASS", "arithmetic", now["commit"]))

    def test_other_code_than_the_commit_says_is_review(self):
        now, older = self.code("HEAD"), self.code(released.PACKAGES["upgrade-before"][2])
        self.assertEqual(released.own(self.copied("upgrade-now", {"commit": "HEAD", "code": older["code"]}))["decision"], "REVIEW")
        self.assertEqual(released.own(self.copied("upgrade-now", {"commit": "no-such", "code": now["code"]}))["decision"], "REVIEW")

    def test_a_run_made_here_never_gets_the_decision_of_a_recorded_one(self):
        run = self.copied("upgrade-now", None)
        self.assertIsNone(Runs(run.parent, None).show(run.name)["release"])


class Reporting(Served):
    def test_a_report_is_given_for_a_failed_future_only(self) -> None:
        runs = Runs(RECORDED, None)
        name = next(RECORDED.glob("upgrade-before-0*")).name
        self.assertEqual(runs.report(name, "root:30")["future"], "root:30")
        for world in ("root:0", "root:999", "../x"):
            with self.assertRaises(NotAllowed):
                runs.report(name, world)
        with self.assertRaises(NotAllowed):
            runs.report("../" + name, "root:30")

    def test_the_page_gets_the_report_of_the_future_that_it_names(self) -> None:
        self.app.runs = Runs(RECORDED, None)
        name = next(RECORDED.glob("upgrade-before-0*")).name
        for world in ("root:30", "root:31"):
            status, said = self.ask(f"/api/report/{name}/{world.replace(':', '%3A')}")
            self.assertEqual((status, json.loads(said)["future"]), (200, world))
        self.assertEqual(self.ask(f"/api/report/{name}/root:0")[0], 400)


if __name__ == "__main__":
    unittest.main()
