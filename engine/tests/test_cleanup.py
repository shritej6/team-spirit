"""After a run all that it made is gone, however it ended, and nothing else is gone.

Each test ends a run in another way: normally, by a limit, by a fault, by Ctrl-C or
by a kill. Then it looks for machines, disks and points in the simulated cluster,
for processes, and for files in the folder of the run. Things of others stand
beside them and must stay: some of another person, some of another run, and some
that were kept for a person.
"""

from __future__ import annotations

import json
import signal
import socket
import sqlite3
import subprocess
import sys
import time
import unittest
from contextlib import closing

from engine.tests.test_explore import ROOT, SILENT, VX, Run
from engine.tests.test_lost import TwoServers

# Files that stay: the ledger, and what the tests and the simulated cluster made.
OURS_TO_KEEP = {"run.db", "models", "things", "lock", "captures"}
OTHERS = ("somebody's", "qf-00000000-of-another-run", "kept-by-a-person")


def plant(run: Run) -> dict[str, list[str]]:
    """Adds a machine, a point and a disk for each of OTHERS, which no run may touch.
    Returns their ids."""
    things, pids = run.left(), []
    for number, name in enumerate(OTHERS):
        pids.append(subprocess.Popen([sys.executable, "-c", "import time; time.sleep(600)"],
                                     start_new_session=True))
        disk = {"id": f"disk_other{number}", "name": name}
        things["disk"].append(disk)
        things["point"].append({"id": f"point_other{number}", "name": name, "of": "x", "state": "ready"})
        things["machine"].append({"id": f"machine_other{number}", "name": name, "disk": disk["id"],
                                  "pid": pids[-1].pid})
    (run.folder / "things").write_text(json.dumps(things))
    run.others = pids
    return {kind: [f"{kind}_other{number}" for number in range(len(OTHERS))]
            for kind in ("machine", "point", "disk")}


def left_over(run: Run, others: dict[str, list[str]]) -> list[str]:
    """Everything that is wrong, in words: what was left, and what of others is gone."""
    things, wrong = run.left(), []
    for kind, stay in others.items():
        there = [thing["id"] for thing in things[kind]]
        wrong += [f"{one} was left" for one in there if one not in stay]
        wrong += [f"{one} of somebody else is gone" for one in stay if one not in there]
    wrong += [f"the process {line} was left" for line in processes(run)]
    wrong += [f"a process of somebody else is gone: {other.pid}" for other in run.others
              if other.poll() is not None]
    wrong += [f"the file {path.name} was left" for path in run.folder.iterdir()
              # A NAME.json is the memory of a simulated machine, its cluster's own.
              if path.name not in OURS_TO_KEEP and path.suffix != ".json"]
    return sorted(wrong)


def processes(run: Run) -> list[str]:
    """The engine of this run and its simulated machines, if any still run. All of them have
    the folder of the run in their command."""
    lines = subprocess.run(["ps", "-axo", "pid=,command="], capture_output=True, text=True,
                           check=True).stdout.splitlines()
    return [line.strip()[:120] for line in lines if str(run.folder) in line and "ps -axo" not in line]


class Cleanup(unittest.TestCase):
    def begin(self, *programs: str, kind: type[Run] = Run, **environment: str) -> Run:
        """A run of these programs, with the things of others beside it."""
        run = kind(*programs)
        run.environment |= environment
        self.addCleanup(run.close)
        self.others = plant(run)
        self.addCleanup(lambda: [(other.kill(), other.wait()) for other in run.others])
        return run

    def clear(self, run: Run) -> str:
        """Runs `engine clear`, which must succeed. Returns what it logged."""
        vx = str(ROOT / "engine/tests/test_lost.py") if isinstance(run, TwoServers) else VX
        done = subprocess.run(
            [sys.executable, "-m", "engine", "clear", "--ledger", str(run.ledger), "--vx", vx,
             "--socket", str(run.folder / "s")],
            cwd=ROOT, env=run.environment, capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stderr

    def clean(self, run: Run) -> None:
        """Fails unless only the things of others and the ledger are left."""
        until = time.monotonic() + 30  # a busy computer lists a killed process for some time
        while (wrong := left_over(run, self.others)) and time.monotonic() < until:
            time.sleep(0.2)
        self.assertEqual(wrong, [])
        self.assertIn("root", run.worlds())  # the evidence stays, and can be read

    def until_it_runs(self, run: Run, world: str = "root:1") -> None:
        """Waits until `world` has a machine of its own."""
        until = time.monotonic() + 30
        while time.monotonic() < until:
            if run.ledger.exists():
                with closing(sqlite3.connect(run.ledger)) as ledger, ledger:
                    try:
                        if ledger.execute("SELECT 1 FROM worlds WHERE name = ? AND state = 'running'"
                                          " AND machines != '[]'", (world,)).fetchone():
                            return
                    except sqlite3.OperationalError:
                        pass  # its tables are still being made
            time.sleep(0.05)
        self.fail(f"{world} never ran")

    def killed(self, run: Run, *stage: str) -> None:
        """Runs an engine that kills itself at `stage` (see killed.py)."""
        run.module, run.environment["KILL_AT"] = "engine.tests.killed", " ".join(stage)
        engine = run.engine()
        engine.communicate(timeout=60)
        self.assertEqual(engine.returncode, -signal.SIGKILL)
        run.module = "engine"

    def test_a_normal_end(self) -> None:
        run = self.begin("noisy")
        self.assertEqual(run.finish()["unknown"], "0")
        self.clean(run)

    def test_a_normal_end_of_a_group(self) -> None:
        run = self.begin("payer", "shop")
        self.assertEqual(run.finish()["unknown"], "0")
        self.clean(run)

    def test_an_end_by_a_limit_and_then_clear(self) -> None:
        run = self.begin("noisy")
        run.finish("--worlds", "3")
        self.assertTrue(left_over(run, self.others))  # its points: it could go on from them
        self.clear(run)
        self.clean(run)

    def test_a_failure_and_then_clear(self) -> None:
        for broken in ("create", "capture"):
            with self.subTest(broken):
                run = self.begin("mute" if broken == "capture" else "two_halves", FAKE_DOWN=broken)
                run.engine("--world-seconds", "1").communicate(timeout=180)
                del run.environment["FAKE_DOWN"]
                self.clear(run)
                self.clean(run)

    def test_ctrl_c_and_then_clear(self) -> None:
        # If this test ignores Ctrl-C, as a job in the background may, its children do too.
        before = signal.signal(signal.SIGINT, signal.default_int_handler)
        self.addCleanup(signal.signal, signal.SIGINT, before)
        run = self.begin("mute")
        engine = run.engine()
        self.until_it_runs(run)
        engine.send_signal(signal.SIGINT)
        _, said = engine.communicate(timeout=60)
        self.assertEqual(engine.returncode, 130, said)
        self.clear(run)
        self.clean(run)

    def test_a_kill_and_then_the_same_command(self) -> None:
        run = self.begin("two_halves")
        self.killed(run, "Cluster.fork after 1")
        self.assertTrue(left_over(run, self.others))
        self.assertEqual(run.finish()["unknown"], "0")
        self.clean(run)

    def test_a_kill_and_then_clear(self) -> None:
        for stage in ("Ledger.freeze after 1", "Cluster.capture after 1", "Ledger.split after 1",
                      "Cluster.fork after 1", "Ledger.verdict after 1", "Cluster.forget before 1"):
            with self.subTest(stage):
                run = self.begin("two_halves")
                self.killed(run, stage)
                self.assertTrue(left_over(run, self.others))
                self.clear(run)
                self.clean(run)

    def test_a_lost_server_that_comes_back(self) -> None:
        run = self.begin("noisy", kind=TwoServers, CUT="copy 4")
        self.assertEqual(run.finish(*SILENT)["unknown"], "0")
        self.assertIn("still holds", self.clear(run))
        wrong = left_over(run, self.others)
        self.assertTrue(wrong and all(one.startswith("disk_") for one in wrong), wrong)
        run.vx("server", "back")
        self.clear(run)
        self.clean(run)

    def test_clear_twice_and_before_any_run(self) -> None:
        run = self.begin("two_halves")
        self.clear(run)
        self.assertFalse(run.ledger.exists())  # clear makes no ledger of its own
        run.finish()
        self.clear(run)
        self.clear(run)
        self.clean(run)

    def test_clear_leaves_the_socket_of_an_engine_that_runs(self) -> None:
        run = self.begin("two_halves")
        with socket.socket(socket.AF_UNIX) as other:
            other.bind(str(run.folder / "s"))
            other.listen()
            self.clear(run)
            self.assertTrue((run.folder / "s").exists())

    def test_each_thing_that_is_left_or_gone_is_noticed(self) -> None:
        """Tests `left_over` itself: it must find each thing that is planted or taken away."""
        run = self.begin("two_halves")
        run.finish()
        self.clean(run)
        right = run.left()
        for kind in ("machine", "point", "disk"):
            self.plant_things(run, right | {kind: [*right[kind], {"id": "new", "pid": 0}]})
            self.assertEqual(left_over(run, self.others), ["new was left"])
            self.plant_things(run, right | {kind: right[kind][1:]})
            self.assertEqual(left_over(run, self.others), [f"{kind}_other0 of somebody else is gone"])
        self.plant_things(run, right)
        (run.folder / "forgotten").touch()
        self.assertEqual(left_over(run, self.others), ["the file forgotten was left"])
        (run.folder / "forgotten").unlink()
        process = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)", str(run.folder)])
        self.addCleanup(process.wait)
        self.addCleanup(process.kill)
        self.assertIn(f"the process {process.pid} ", left_over(run, self.others)[0])

    def plant_things(self, run: Run, things: dict) -> None:
        (run.folder / "things").write_text(json.dumps(things))


if __name__ == "__main__":
    unittest.main()
