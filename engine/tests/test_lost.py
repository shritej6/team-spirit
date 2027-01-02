#!/usr/bin/env python3
"""A server that is lost early, in the middle, late or for a moment changes no result.

The cluster is simulated: no real server is lost here. Each test compares a run that
lost a server with an undisturbed one, world by world.

This file is also two programs. As `vx` it is `fake_vx.py` with two servers, A and B,
and every second copy is on B. B is lost at the copy or the save that CUT names, such
as "copy 4" or "save 1". LOSS says how:
  power  its machines are dead at once
  link   they stand still, and go on when B is back. By then Virtax may have given
         them up, and their worlds may run a second time on server A
While B is lost, its machines cannot be stopped. They can be removed only after
GIVEN_UP seconds, and their disks stay held. `vx server back` brings B back. With
BACK=again B comes back at the moment when a world of a lost machine starts again.
With the word `explore` it is an engine with a planted fault: see `forgetful_engine`.
"""

from __future__ import annotations

import contextlib
import json
import os
import shutil
import signal
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import closing
from dataclasses import replace
from fractions import Fraction
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))

from engine.ledger import Ledger  # noqa: E402 - a program has no path to it before
from engine.records import Asked, Split  # noqa: E402 - a program has no path to it before
from engine.tests.test_explore import SILENT, Run  # noqa: E402 - a program has no path to it before

VX = str(Path(__file__).resolve())
GIVEN_UP = 1.0
ENDED = ("passed", "failed")


# The two servers


def alert(pid: int, what: signal.Signals) -> None:
    """Sends a signal to a simulated machine, if it still runs."""
    with contextlib.suppress(ProcessLookupError):  # its program had ended
        os.kill(pid, what)


def lose(things: dict) -> None:
    """Server B is lost now: its machines are killed or stand still, and are written down."""
    how = signal.SIGSTOP if os.environ.get("LOSS") == "link" else signal.SIGKILL
    there = [machine for machine in things["machine"] if machine.get("on") == "b"]
    for machine in there:
        alert(machine["pid"], how)
    things["b"] |= {"up": False, "at": time.time(), "lost": {
        machine["id"]: machine["name"] for machine in there}, "pids": [machine["pid"] for machine in there]}


def come_back(things: dict) -> None:
    things["b"]["up"] = True
    for pid in things["b"]["pids"]:
        alert(pid, signal.SIGCONT)


def remove_lost(things: dict, machine: dict, refused: str) -> str | None:
    """Virtax forgets the machine. Its disk stays, and so does a process that stands still."""
    if time.time() - things["b"]["at"] < GIVEN_UP:
        return refused
    things["machine"].remove(machine)
    next(disk for disk in things["disk"] if disk["id"] == machine["disk"])["held"] = True
    return None


def act(fake, real, things: dict, words: list[str], name: str) -> object:
    """In place of `fake_vx.act`, which is `real` here: adds server B to it."""
    b = things.setdefault("b", {"up": True, "copies": 0, "copy": 0, "save": 0})
    of = {thing["id"]: thing for kind in ("machine", "disk") for thing in things[kind]}
    thing = of.get(words[2], {}) if len(words) > 2 else {}
    here = thing.get("on") == "b"
    match words:
        case ["server", "back"]:
            return come_back(things)
        case ["machine", "stop", _] if here and not b["up"]:
            return fake.CONFLICT
        case ["machine", "remove", _] if here and not b["up"]:
            return remove_lost(things, thing, fake.CONFLICT)
        case ["disk", "remove", _] | ["machine", "create", _, _] if thing.get("held") and not b["up"]:
            return fake.HELD
    done = real(things, words, name)
    if words[:2] == ["machine", "create"] and isinstance(done, dict):
        b["copies"] += 1
        if b["up"] and b["copies"] % 2:
            done["on"] = "b"
            count(things, "copy")
        elif not b["up"] and os.environ.get("BACK") == "again" and name in b["lost"].values():
            come_back(things)
    if words[:2] == ["machine", "capture"] and here and count(things, "save"):
        done["state"] = "failed"  # the server went before the save was whole
    return done


def count(things: dict, what: str) -> bool:
    """Counts B's copies and saves; whether B is lost at this one."""
    things["b"][what] += 1
    now = os.environ.get("CUT") == f"{what} {things['b'][what]}" and things["b"]["up"]
    if now:
        lose(things)
    return now


def vx() -> None:
    from engine.tests import fake_vx
    real = fake_vx.act
    fake_vx.act = lambda *given: act(fake_vx, real, *given)
    fake_vx.main()


# What is looked at after a loss. scripts/test-recovery.sh asks the same of real machines.


def rows(ledger: Path, question: str, *values: object) -> list[tuple]:
    with closing(sqlite3.connect(ledger)) as opened:
        return opened.execute(question, values).fetchall()


def verdicts(ledger: Path) -> dict[str, str]:
    """Each world that has a verdict, and which."""
    return dict(rows(ledger, "SELECT name, state FROM worlds WHERE state IN ('passed', 'failed')"))


def story(ledger: Path, at: float, lost: list[str]) -> dict:
    """What the ledger says of a loss, at the time `at`, of the machines `lost`: what had
    ended before, what started again, and how long that took."""
    moves = rows(ledger, "SELECT at, world, state FROM moves ORDER BY n")
    ran, again = set(), {}
    for when, world, state in moves:
        if state == "running":
            ran.add(world)
        elif state == "planned" and world in ran:
            again.setdefault(world, when)
    ends = {world: when for when, world, state in moves if state in ENDED}
    over = ends | {world: when for when, world, state in moves if state == "split"}
    marks = ",".join("?" * len(lost))
    there = {world for (world,) in rows(
        ledger, f"SELECT world FROM machines WHERE machine IN ({marks})", *lost)}
    late = [over[world] for world in again if world in over]
    return {
        "ended_before": sorted(world for world, when in ends.items() if when < at),
        "on_the_lost_machines": sorted(there), "started_again": sorted(again),
        "without_result": sorted(world for world in again if world not in over),
        "seconds_until_the_first_was_planned_again": round(min(again.values()) - at, 2) if again else None,
        "seconds_until_the_last_of_them_ended": round(max(late) - at, 2) if late else None,
    }


def problems(calm: Path, cut: Path, at: float, lost: list[str]) -> list[str]:
    """Every way in which a run that lost a server differs from an undisturbed one."""
    wanted, found, told = verdicts(calm), verdicts(cut), story(cut, at, lost)
    wrong = [f"{world} has no result" for world in sorted(wanted.keys() - found.keys())]
    wrong += [f"{world} is not in the undisturbed run" for world in sorted(found.keys() - wanted.keys())]
    wrong += [f"{world} {wanted[world]} undisturbed, and {found[world]} now"
              for world in sorted(wanted.keys() & found.keys()) if wanted[world] != found[world]]
    wrong += [f"{world} was counted {runs} times" for world, runs in rows(
        cut, "SELECT name, runs FROM worlds WHERE state IN ('passed', 'failed') AND runs != 1")]
    for world, times in rows(cut, "SELECT world, count(*) FROM moves WHERE state IN ('passed', 'failed')"
                                  " GROUP BY world HAVING count(*) > 1"):
        wrong.append(f"{world} ended {times} times")
    wrong += [f"{world} started again, and was on no lost machine"
              for world in told["started_again"] if world not in told["on_the_lost_machines"]]
    return wrong


def checked(ledger: Path, totals: dict) -> subprocess.CompletedProcess:
    """Runs the separate checker, which adds up the exported worlds itself. Its exit code is
    0 when it gets the totals that the engine says."""
    lines = subprocess.run([sys.executable, "-m", "engine", "export", "--ledger", str(ledger)],
                           cwd=ROOT, check=True, capture_output=True, text=True).stdout
    export = ledger.with_suffix(".worlds")
    export.write_text(lines)
    claim = [totals[part] for part in ("failed", "passed", "unknown")]
    return subprocess.run([sys.executable, "-m", "checker", "--claim", *claim, str(export)],
                          cwd=ROOT, capture_output=True, text=True)


class TwoServers(Run):
    """A run whose copies are on two servers."""

    def __init__(self, *programs: str, **environment: str) -> None:
        super().__init__(*programs)
        self.environment |= environment

    def engine(self, *more: str) -> subprocess.Popen:
        return super().engine("--vx", VX, *more)

    def vx(self, *words: str) -> None:
        subprocess.run([VX, *words], env=self.environment, check=True)

    def clear(self) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, "-m", "engine", "clear", "--ledger", str(self.ledger), "--vx", VX],
                              cwd=ROOT, env=self.environment, capture_output=True, text=True, timeout=50)

    def things(self) -> list[str]:
        """The ids of all machines, points and disks that are still there."""
        left = self.left()
        return [thing["id"] for kind in ("machine", "point", "disk") for thing in left[kind]]

    def until_lost(self) -> dict:
        """Waits until B is lost, and returns what is known of B."""
        until = time.monotonic() + 40
        while "at" not in (b := self.left().get("b", {})):
            if time.monotonic() > until:
                raise AssertionError("the server was never lost")
            time.sleep(0.02)
        return b

    def alive(self) -> list[int]:
        """The processes of B's machines that still run."""
        found = []
        for pid in self.left()["b"].get("pids", []):
            with contextlib.suppress(ProcessLookupError):
                os.kill(pid, 0)
                found.append(pid)
        return found

    def close(self) -> None:
        for pid in self.left().get("b", {}).get("pids", []):
            alert(pid, signal.SIGKILL)
        super().close()


class Lost(unittest.TestCase):
    def begin(self, *programs: str, **environment: str) -> TwoServers:
        run = TwoServers(*programs, **environment)
        self.addCleanup(run.close)
        return run

    def calm(self, *programs: str) -> tuple[TwoServers, dict]:
        """An undisturbed run on both servers, and its totals."""
        run = self.begin(*programs)
        return run, run.finish()

    def same(self, calm: tuple[TwoServers, dict], run: TwoServers, result: dict) -> dict:
        """Fails unless the run that lost B ended as the undisturbed one did. Returns its `story`."""
        b = run.left()["b"]
        self.assertIn("at", b, "the server was never lost")
        self.assertEqual(problems(calm[0].ledger, run.ledger, b["at"], list(b["lost"])), [])
        for part in ("failed", "passed", "unknown", "worlds"):
            self.assertEqual(result[part], calm[1][part])
        check = checked(run.ledger, result)
        self.assertEqual(check.returncode, 0, check.stderr)
        told = story(run.ledger, b["at"], list(b["lost"]))
        if "RECOVERY_OUT" in os.environ:  # for results/recovery-simulated.jsonl
            with open(os.environ["RECOVERY_OUT"], "a") as out:
                out.write(json.dumps({"simulated": True, "test": self.id().rpartition(".")[2],
                                      "futures": len(verdicts(run.ledger)), **told}) + "\n")
        return told

    def lost_at(self, loss: str, cut: str, least: int, most: int) -> None:
        """B is lost at `cut` and stays away. From `least` to `most` of the 16 futures must
        have ended by then. In an undisturbed run B gets 8 copies."""
        calm = self.calm("noisy")
        run = self.begin("noisy", CUT=cut, LOSS=loss)
        run.module = "engine.tests.brief"  # other tests here wait as long as the engine does
        told = self.same(calm, run, run.finish(*SILENT))
        self.assertGreaterEqual(len(told["ended_before"]), least)
        self.assertLessEqual(len(told["ended_before"]), most)
        self.assertTrue(told["started_again"])
        # Its disks are held while it is away, and go when it is back.
        held = [disk["id"] for disk in run.left()["disk"] if disk.get("held")]
        self.assertEqual((run.things(), bool(held)), (held, True))
        run.vx("server", "back")
        self.assertEqual(run.clear().returncode, 0)
        self.assertEqual(run.things(), [])

    def test_power_lost_early(self) -> None:
        self.lost_at("power", "copy 1", 0, 3)

    def test_power_lost_in_the_middle(self) -> None:
        self.lost_at("power", "copy 4", 3, 11)

    def test_power_lost_late(self) -> None:
        self.lost_at("power", "copy 8", 10, 15)

    def test_link_lost_early(self) -> None:
        self.lost_at("link", "copy 1", 0, 3)

    def test_link_lost_in_the_middle(self) -> None:
        self.lost_at("link", "copy 4", 3, 11)

    def test_link_lost_late(self) -> None:
        self.lost_at("link", "copy 8", 10, 15)

    def test_a_link_lost_for_a_moment_starts_nothing_again(self) -> None:
        calm = self.calm("noisy")
        run = self.begin("noisy", CUT="copy 4", LOSS="link")
        engine = run.engine("--world-seconds", "20")
        run.until_lost()
        time.sleep(1)
        run.vx("server", "back")
        out, said = engine.communicate(timeout=60)
        told = self.same(calm, run, json.loads(out or self.fail(said)))
        self.assertEqual(told["started_again"], [])
        self.assertEqual(run.things(), [])

    def test_power_lost_for_a_moment_starts_only_its_futures_again(self) -> None:
        calm = self.calm("noisy")
        run = self.begin("noisy", CUT="copy 4", LOSS="power")
        engine = run.engine(*SILENT)
        run.until_lost()
        run.vx("server", "back")  # an instant restart: its machines are dead, its disks are free
        out, said = engine.communicate(timeout=60)
        told = self.same(calm, run, json.loads(out or self.fail(said)))
        self.assertTrue(told["started_again"])
        self.assertEqual(run.things(), [])

    def returned(self, **more: str) -> tuple[TwoServers, dict]:
        """B is back with its old machines when the world of one of them starts again. So that
        world runs twice at the same time. The limit of 2 s is short on purpose. With a longer
        one all other worlds would have ended. The engine with the planted fault would then
        stop at the verdict of the old machine, before the second verdict comes."""
        run = self.begin("noisy", CUT="copy 1", LOSS="link", BACK="again", FAKE_LATE="0.7", **more)
        return run, run.finish("--world-seconds", "2")

    def test_an_old_machine_that_comes_back_is_not_counted(self) -> None:
        calm = self.calm("noisy")
        run, result = self.returned()
        self.assertTrue(self.same(calm, run, result)["started_again"])
        until = time.monotonic() + 10
        while run.alive() and time.monotonic() < until:  # refused, its program ends
            time.sleep(0.1)
        self.assertEqual(run.alive(), [])

    def test_that_test_notices_an_engine_that_counts_it(self) -> None:
        """An engine that counts the old machine must be caught here, and by the checker."""
        calm = self.calm("noisy")
        TwoServers.module = "engine.tests.test_lost"
        self.addCleanup(setattr, TwoServers, "module", "engine")
        run, result = self.returned()
        b = run.left()["b"]
        found = problems(calm[0].ledger, run.ledger, b["at"], list(b["lost"]))
        self.assertTrue([problem for problem in found if "was counted 2 times" in problem], found)
        # More than all of the chance has ended: the checker takes no such claim.
        self.assertLess(Fraction(result["unknown"]), 0)
        self.assertNotEqual(checked(run.ledger, result).returncode, 0)

    def test_a_server_lost_while_a_copy_is_saved(self) -> None:
        calm = self.calm("uneven")
        run = self.begin("uneven", CUT="save 1")
        told = self.same(calm, run, run.finish(*SILENT))
        self.assertTrue(told["started_again"])

    def test_a_group_that_loses_one_of_its_machines(self) -> None:
        calm = self.calm("payer", "shop")  # each copy of the group has a machine on each server
        run = self.begin("payer", "shop", CUT="copy 2")
        result = run.finish(*SILENT)
        self.assertTrue(self.same(calm, run, result)["started_again"])
        self.assertEqual(result["failed"], "1/3")

    def test_an_engine_killed_after_the_loss_goes_on_to_the_same_result(self) -> None:
        calm = self.calm("noisy")
        run = self.begin("noisy", CUT="copy 4")
        engine = run.engine(*SILENT)
        run.until_lost()
        engine.kill()
        engine.communicate()
        result = run.finish(*SILENT)
        b = run.left()["b"]
        # The starts that the kill interrupted are planned again too, on either server.
        self.assertEqual([problem for problem in problems(calm[0].ledger, run.ledger, b["at"], list(b["lost"]))
                          if "started again" not in problem], [])
        self.assertEqual(result["worlds"], calm[1]["worlds"])
        self.assertEqual(checked(run.ledger, result).returncode, 0)

    def test_the_first_machine_lost_before_it_was_saved_leaves_all_unknown(self) -> None:
        run = self.begin("noisy", FAKE_SLOW="1")
        os.kill(run.left()["machine"][0]["pid"], signal.SIGKILL)
        result = run.finish("--world-seconds", "1")
        self.assertEqual((result["failed"], result["passed"], result["unknown"]), ("0", "0", "1"))
        self.assertEqual(result["stopped"]["reason"], "no result from some")
        self.assertEqual(checked(run.ledger, result).returncode, 0)


class Limited(unittest.TestCase):
    """A fault that was found on a real server. Under a limit on futures, one that was lost
    gave its place to another one that is as likely, and ended without a result."""

    def test_a_lost_future_runs_again_before_a_new_one_as_likely(self) -> None:
        with tempfile.TemporaryDirectory() as folder, closing(Ledger(Path(folder) / "run.db")) as ledger:
            ledger.begin("first")
            tenth = Fraction(1, 10)
            ledger.split(ledger.world("root"), Split("root", 0, {"kind": "draw"}, ("point",), 3, False),
                         [("none", tenth), ("6", tenth), ("59", tenth)])
            lost = ledger.world("root:6")
            ledger.starting(lost)
            ledger.again(lost, "it gave no verdict in time", 3)
            self.assertEqual(ledger.likeliest(begun=False).name, "root:6")


class Needed(unittest.TestCase):
    """A world that runs may be lost, and then starts from its parent's point again."""

    def test_a_point_is_needed_until_every_world_from_it_has_ended(self) -> None:
        with tempfile.TemporaryDirectory() as folder, closing(Ledger(Path(folder) / "run.db")) as ledger:
            ledger.begin("first")
            ledger.split(ledger.world("root"), Split("root", 0, {"kind": "draw"}, ("point",), 2, True),
                         [("0", Fraction(1, 2)), ("1", Fraction(1, 2))])
            self.assertFalse(ledger.settled("root"), "one runs, and one is planned")
            ledger.verdict(ledger.world("root:0"), Asked("first", 1, {"kind": "verdict"}), True, "", 1)
            self.assertFalse(ledger.settled("root"), "one is planned")
            ledger.starting(ledger.world("root:1"))
            self.assertFalse(ledger.settled("root"), "one runs")
            ledger.started(ledger.world("root:1"), ("copy",), ledger.split_of("root"))
            ledger.verdict(ledger.world("root:1"), Asked("copy", 1, {"kind": "verdict"}), True, "", 1)
            self.assertTrue(ledger.settled("root"))


class Faults(unittest.TestCase):
    """`problems` and the checker name each planted fault, in a ledger that is right without it."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.calm = TwoServers("noisy")
        cls.addClassCleanup(cls.calm.close)
        cls.totals = cls.calm.finish()

    def planted(self, *changes: str) -> tuple[list[str], int]:
        """What `problems` says of a copy of the ledger with these changes, and the checker's exit code."""
        bad = self.calm.folder / "bad.db"
        shutil.copy(self.calm.ledger, bad)
        with closing(sqlite3.connect(bad)) as ledger:
            for change in changes:
                ledger.execute(change)
            ledger.commit()
        return problems(self.calm.ledger, bad, time.time(), []), checked(bad, self.totals).returncode

    def test_no_fault(self) -> None:
        self.assertEqual(self.planted(), ([], 0))

    def test_a_missing_result(self) -> None:
        found = self.planted("UPDATE worlds SET state = 'silent' WHERE name = 'root:0'")
        self.assertEqual(found, (["root:0 has no result"], 1))

    def test_another_verdict(self) -> None:
        found, code = self.planted("UPDATE worlds SET state = 'failed' WHERE name = 'root:0'")
        self.assertIn("root:0 passed undisturbed, and failed now", found)
        self.assertIn("root:0 ended 2 times", found)  # a complete verdict did not stay
        self.assertEqual(code, 1)

    def test_a_verdict_counted_twice(self) -> None:
        found, _ = self.planted("UPDATE worlds SET runs = 2 WHERE name = 'root:0'")
        self.assertEqual(found, ["root:0 was counted 2 times"])

    def test_a_future_started_again_without_need(self) -> None:
        found, _ = self.planted(*(f"UPDATE worlds SET state = '{state}' WHERE name = 'root:0'"
                                  for state in ("running", "planned", "running", "passed")))
        self.assertIn("root:0 started again, and was on no lost machine", found)


def forgetful_engine() -> int:
    """An engine with a planted fault: it also hears a machine that its world no longer has."""
    from engine import __main__, ledger
    known = ledger.Ledger.of_machine

    def of_any(self: ledger.Ledger, machine: str) -> ledger.World | None:
        world = known(self, machine)
        if world is None or machine in world.machines:
            return world
        return replace(world, machines=(*world.machines, machine))

    ledger.Ledger.of_machine = of_any
    return __main__.main()


if __name__ == "__main__":
    sys.exit(forgetful_engine() if sys.argv[1:2] == ["explore"] else vx())
