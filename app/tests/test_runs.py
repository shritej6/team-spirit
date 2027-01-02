"""How a run starts, ends and is read, what the page may ask for, and how far a release decision
was checked: python3 -m unittest discover -t . -s app/tests"""

from __future__ import annotations

import json
import sqlite3
import subprocess
import tempfile
import threading
import time
import unittest
import unittest.mock
from contextlib import closing
from pathlib import Path

from app import cluster, record, released
from app.going import Going
from app.programs import PROGRAMS, VERSIONS
from app.runs import NotAllowed, Runs
from app.tests.test_app import make_run

# The server whose power may be cut.
B = {"name": "b", "address": "10.0.0.2", "health": "alive"}


class Case(unittest.TestCase):
    """A folder for runs, and a cluster that answers nothing."""
    def setUp(self) -> None:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)
        self.replace(cluster, "vx", lambda *_: {})

    def replace(self, where: object, name: str, other: object) -> None:
        """Puts `other` in the place of a name until the test ends."""
        patch = unittest.mock.patch.object(where, name, other)
        patch.start()
        self.addCleanup(patch.stop)

    def run_of(self, name: str, program: str | None, began: int = 1, **more: object) -> Path:
        run = make_run(self.folder, name)
        about = {"title": "T", "began": began, "failed_to_run": False, "program": program} | more
        (run / "about.json").write_text(json.dumps(about))
        return run


class Starting(Case):
    """Runs started by the app. In place of the real script `cat` runs, until the test ends it."""

    def setUp(self) -> None:
        super().setUp()
        self.replace(Runs, "_begin", self.begin)
        self.addCleanup(self.followed)
        self.began: list[list[str]] = []
        self.runs = Runs(self.folder / "runs", self.folder / "qpu.ko", "b")

    def begin(self, run: Path, chosen: object, numbers: list[str], going: int) -> subprocess.Popen[bytes]:
        """Stands in for Runs._begin, and keeps the numbers that it was given."""
        self.began.append(numbers)
        self.child = subprocess.Popen(["cat"], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, pass_fds=[going])
        self.addCleanup(self.child.wait)
        self.addCleanup(self.child.terminate)
        return self.child

    def followed(self) -> None:
        """Waits for the thread that notes the end of a run, because it writes into the folder of this test."""
        for thread in threading.enumerate():
            if "_follow" in thread.name:
                thread.join(30)

    def test_only_numbers_in_range_start_anything(self) -> None:
        for worlds, parallel in ((0, 1), (5001, 1), (-1, 1), (1, 0), (1, 33)):
            with self.assertRaisesRegex(NotAllowed, "out of range"):
                self.runs.start("vote", worlds, parallel)
        self.assertEqual((self.began, self.runs.active()), ([], None))

    def test_the_largest_numbers_start_one_run_and_no_second(self) -> None:
        name = self.runs.start("vote", 5000, 32)
        self.assertEqual((self.began, self.runs.active()), ([["5000", "32"]], name))
        with self.assertRaisesRegex(NotAllowed, "a run is going on"):
            self.runs.start("vote", 1, 1)
        self.assertEqual(len(self.began), 1)
        about = self.runs.show(name)
        self.assertEqual((about["active"], about["checked"], about["comparable"]), (True, False, False))

    def test_the_end_of_a_run_is_seen_without_being_asked(self) -> None:
        name = self.runs.start("vote", 1, 1)
        self.child.communicate()
        decision = self.folder / "runs" / name / "release.json"       # written last
        until = time.monotonic() + 30
        while not decision.exists() and time.monotonic() < until:
            time.sleep(0.02)
        about = json.loads((decision.parent / "about.json").read_text())
        self.assertEqual((about["failed_to_run"], self.runs.active()), (False, None))
        self.assertGreaterEqual(about["ended"], about["began"])

    def test_power_is_not_cut_without_a_server_or_before_a_future_began(self) -> None:
        cut: list[str] = []
        self.replace(cluster, "cut_power", cut.append)
        self.replace(cluster, "servers", lambda: [B | {"name": "a", "address": "10.0.0.1"}, B])
        name = self.runs.start("vote", 1, 1)
        with self.assertRaisesRegex(NotAllowed, "no future has started"):
            self.runs.cut()
        make_run(self.folder, "other").joinpath("run.db").rename(self.folder / "runs" / name / "run.db")
        self.runs.second = "c"
        with self.assertRaisesRegex(NotAllowed, "no such server"):
            self.runs.cut()
        self.runs.second = None
        with self.assertRaisesRegex(NotAllowed, "with --second"):
            self.runs.cut()
        self.assertEqual(cut, [])
        self.runs.second = "b"
        self.runs.cut()
        self.assertEqual(cut, ["10.0.0.2"])


class Inside(Case):
    def test_a_command_has_a_length_and_a_whole_folder_and_a_silent_machine_is_said(self) -> None:
        self.run_of("one", "vote")
        self.replace(cluster.Machines, "kept", lambda _: {"m3"})
        asked: list[tuple] = []
        self.replace(cluster, "inside", lambda *words: asked.append(words) or {})
        runs = Runs(self.folder, self.folder / "qpu.ko")
        for command, folder in (("", "/"), ("x" * 2001, "/"), ("ls", "here"), ("ls", "/" + "x" * 2000)):
            with self.assertRaisesRegex(NotAllowed, "empty or too long"):
                runs.inside("one", "root:1", command, folder)
        self.assertEqual(asked, [])
        runs.inside("one", "root:1", "x" * 2000, "/" + "x" * 1999)
        runs.inside("one", "root:1", "w", "/")
        self.assertEqual([one[0] for one in asked], ["m3", "m3"])

        def silent(*_: str) -> None:
            raise subprocess.TimeoutExpired("vx", 15)
        self.replace(cluster, "inside", silent)
        with self.assertRaisesRegex(NotAllowed, "did not answer"):
            runs.inside("one", "root:1", "ls", "/")


class Cluster(Case):
    def test_power_is_cut_by_the_script_with_the_address(self) -> None:
        script = self.folder / "scripts/cut-power.sh"
        script.parent.mkdir()
        script.write_text('#!/bin/sh\nprintf %s "$*" >"$0.asked"\n')
        script.chmod(0o755)
        self.replace(cluster, "ROOT", self.folder)
        cluster.cut_power("10.0.0.2")
        self.assertEqual(Path(f"{script}.asked").read_text(), "10.0.0.2")

    def test_only_workers_are_servers_and_only_kept_machines_that_run_are_kept(self) -> None:
        self.replace(cluster, "vx", lambda what, _: {"members": [{"kind": "control", "name": "a"}, {"kind": "worker", "name": "b", "at": "x"}]}
                     if what == "node" else {"machines": [{"id": "m1", "name": "kept-1", "phase": "running"}, {"id": "m2", "phase": "running"},
                                                          {"id": "m3", "name": "kept-2", "phase": "stopped", "on": "b"}]})
        self.assertEqual(cluster.servers(), [{"name": "b", "health": None, "address": "x"}])
        machines = cluster.Machines()
        self.assertEqual((machines.kept(), machines.places()), ({"m1"}, {"m3": "b"}))

    def test_machines_are_asked_for_once_in_a_second_and_always_for_their_places(self) -> None:
        asked, now = [], [100.0]
        self.replace(cluster, "vx", lambda *words: asked.append(words) or {"machines": []})
        self.replace(cluster.time, "monotonic", lambda: now[0])
        machines = cluster.Machines()
        machines.kept(), machines.kept()
        self.assertEqual(len(asked), 1)
        now[0] += 1.1
        machines.kept(), machines.places()
        self.assertEqual(len(asked), 2)
        now[0] += 0.1
        machines.places()
        self.assertEqual(len(asked), 3)


class Names(Case):
    def test_another_app_sees_the_name_of_the_run_that_goes_on(self) -> None:
        held = Going(self.folder).begin("one")
        self.assertEqual((Going(self.folder).name(), Going(self.folder).begin("two")), ("one", None))
        held.close()
        self.assertEqual((Going(self.folder).name(), Going(self.folder).last()), (None, "one"))


class Versions(Case):
    """Which two runs the page shows side by side."""

    def test_a_run_is_held_against_the_newest_good_one_of_the_other_version(self) -> None:
        first, last = VERSIONS[0][0], VERSIONS[0][-1]
        self.run_of("before", first)
        self.assertIsNone(Runs(self.folder, None).other_version("before"))
        self.run_of("older", last, 2), self.run_of("newer", last, 3)
        self.run_of("bad", last, 4, failed_to_run=True), self.run_of("other", "vote", 5)
        runs = Runs(self.folder, None)
        self.assertEqual(runs.other_version("before"), ("before", "newer"))
        self.assertEqual(runs.other_version("newer"), ("before", "newer"))
        self.assertIsNone(runs.other_version("other"))
        for name in ("other", "none", "../before"):
            with self.assertRaises(NotAllowed):
                runs.compare(name)

    def test_the_newest_run_is_first_and_a_report_needs_a_run(self) -> None:
        self.run_of("old", None, 1), self.run_of("new", None, 2)
        runs = Runs(self.folder, None)
        self.assertEqual([run["name"] for run in runs.names()], ["new", "old"])
        for name in ("none", "../old"):
            with self.assertRaisesRegex(NotAllowed, "no such run"):
                runs.report(name, "root:1")

    def test_what_a_run_that_failed_wrote_last_is_shown(self) -> None:
        run = self.run_of("bad", "vote", failed_to_run=True)
        (run / "output").write_text("x" * 5000 + "the end")
        shown = Runs(self.folder, None).show("bad")
        self.assertEqual((len(shown["output"]), shown["output"][-7:], shown["checked"]), (1500, "the end", False))
        self.run_of("good", "vote").joinpath("output").write_text("fine")
        self.assertNotIn("output", Runs(self.folder, None).show("good"))


class Following(Case):
    """What is written down when a run has ended."""

    def follow(self, code: int) -> tuple[dict, Path]:
        """Follows a run to its end with this exit code. Gives its about.json and its folder."""
        run = self.run_of("one", "vote")
        about = json.loads((run / "about.json").read_text())
        del about["failed_to_run"]
        (run / "about.json").write_text(json.dumps(about | {"look": {}}))
        self.replace(cluster, "vx", lambda *_: {"machines": [
            {"id": "m3", "name": "kept-1", "phase": "running", "on": "c"}, {"id": "m9", "phase": "running"}]})
        ends = iter([None, code, code])
        child = unittest.mock.Mock(returncode=code, poll=lambda: next(ends))
        runs, began = Runs(self.folder, None), time.time()
        runs.module = self.folder / "qpu.ko"
        self.replace(cluster, "inside", lambda machine, command, _: {"output": f"{machine}: {command}"})
        with unittest.mock.patch.object(released, "own", lambda run: {"decision": "REVIEW"}):
            runs._follow(run, child)
        about = json.loads((run / "about.json").read_text())
        self.assertGreaterEqual(about["ended"], began)
        return about, run

    def test_its_end_its_servers_and_what_is_inside_are_kept(self) -> None:
        about, run = self.follow(0)
        self.assertIs(about["failed_to_run"], False)
        self.assertEqual(json.loads((run / "places.json").read_text()), {"m1": "a", "m2": "a", "m3": "c"})
        self.assertEqual(json.loads((run / "release.json").read_text()), {"decision": "REVIEW"})
        seen = json.loads((run / "inside.json").read_text())
        self.assertEqual(seen, {"root:1": {title: f"m3: {command}" for title, command in PROGRAMS["vote"].look.items()}})

    def test_one_that_ended_with_an_error_is_no_good_run(self) -> None:
        self.assertIs(self.follow(1)[0]["failed_to_run"], True)


class Ledger(Case):
    def test_each_world_has_its_last_machine_its_tries_and_its_place_in_the_order(self) -> None:
        run = self.run_of("one", "vote")
        with closing(sqlite3.connect(run / "run.db")) as db, db:
            db.execute("UPDATE machines SET machine = 'm3#2' WHERE machine = 'm3'")
            db.execute("UPDATE worlds SET p = '123456789/1234567890' WHERE name = 'root:2'")
        found = record.read(run / "run.db", {"m3": "b"}, {"m1", "m3"})
        worlds = {world["name"]: world for world in found["worlds"]}
        told = [(worlds[name]["machine"], worlds[name]["tries"], worlds[name]["order"], worlds[name]["server"],
                 worlds[name]["kept"]) for name in ("root:0", "root:1", "root:2")]
        self.assertEqual(told, [("m1", 1, 0, None, False), ("m3", 2, 2, "b", True), (None, 0, None, None, False)])
        self.assertEqual((found["passed"], found["failed"], found["unknown"]), (0.75, 0.125, 0.125))
        self.assertEqual(found["counts"], {"split": 1, "passed": 1, "failed": 1, "silent": 1})
        self.assertEqual((worlds["root:2"]["p"], record._short("1/2345678901")), ("0.1", "1/2345678901"))
        self.assertEqual(record.started(run / "run.db"), 3)


class Decided(Case):
    """Nothing that goes wrong may look like a PASS or a BLOCK."""

    def test_how_far_it_was_checked_is_never_said_to_be_more(self) -> None:
        for states, level in (({"records": "passed", "totals": "passed", "repeated": "passed"}, "application replayed"),
                              ({"records": "passed", "totals": "passed", "repeated": "not done"}, "arithmetic"),
                              ({"records": "passed", "totals": "not done"}, "structure"), ({}, "unchecked"),
                              ({"records": "not done"}, "unchecked"),
                              ({"records": "failed", "totals": "passed", "repeated": "passed"}, "inconsistent")):
            self.assertEqual(released._level({name: {"state": state} for name, state in states.items()}), level)

    def test_a_decision_that_breaks_and_a_run_that_cannot_be_packed_are_review(self) -> None:
        mission = "upgrade-now"
        with unittest.mock.patch("release.decide.decide", side_effect=RuntimeError("it broke")), \
                unittest.mock.patch("evidence.pack.code_ids", return_value={}):
            made = released._decide(self.folder, "", mission, "HEAD", "one", "this run")
        self.assertEqual((made["decision"], made["reasons"]), ("REVIEW", ["could not decide: it broke"]))
        with unittest.mock.patch("evidence.pack.code_ids", return_value={}):
            made = released.own(self.run_of("one", mission))
        self.assertEqual((made["decision"], made["commit"], made["run"]), ("REVIEW", "HEAD", "one"))
        self.assertIsNone(released.own(self.run_of("two", "vote")))

    def test_the_code_of_a_build_is_known_only_when_the_build_says_it(self) -> None:
        self.assertIsNone(released.tested("upgrade-now", self.folder))
        self.assertIsNone(released.tested("vote", self.folder))
        note = self.folder / released.MADE_FROM["now"]
        note.parent.mkdir(parents=True)
        note.write_text('{"commit": "c", "code": {}}')
        self.assertEqual(released.tested("upgrade-now", self.folder), {"commit": "c", "code": {}})


if __name__ == "__main__":
    unittest.main()
