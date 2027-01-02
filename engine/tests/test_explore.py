"""Whole runs of the engine, each as the command that a person types.

The engine is a real process with its real ledger and socket. The cluster is
simulated: fake_vx.py stands for `vx`, and guest.py for the machines. The class `Run`
is used by most other test files here. The expected rates are exact fractions, worked
out by hand from the chances in guest.py and in NOISE and SHOTS below.
"""

import contextlib
import hashlib
import json
import os
import random
import signal
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
import unittest.mock
from fractions import Fraction
from pathlib import Path

from engine.cluster import Cluster, ClusterError, NoRoom

ROOT = Path(__file__).resolve().parents[2]
VX = str(Path(__file__).with_name("fake_vx.py"))
# The two error models that the programs draw from: four independent errors, and a table
# of three recorded shots of which one happens.
NOISE = [Fraction(1, 10)] * 4
SHOTS = ["7/10", "1/5", "1/10"]
# Time limits for a world that never answers. They must be short, and still long enough for a
# healthy one on a busy computer. With a load of 36 on 18 processors a healthy one took up to
# 0.94 s from its start to its verdict, and up to 0.39 s if it asks once.
SILENT, SILENT_IF_ONCE = ("--world-seconds", "3"), ("--world-seconds", "2")


class Run:
    """One run in a folder of its own: its machines, its ledger and its engine.

    `module` is the engine to start. Some tests put one with a planted fault there.
    `environment` takes the FAKE_* names of fake_vx.py."""

    module = "engine"

    def __init__(self, *programs: str, late: float = 0) -> None:
        """Starts one machine for each program. They ask, and wait until an engine is there."""
        self._folder = tempfile.TemporaryDirectory(prefix="qf")
        self.folder = Path(self._folder.name)
        self.ledger = self.folder / "run.db"
        self.environment = {**os.environ, "FAKE_VIRTAX": str(self.folder), "FAKE_LATE": str(late),
                            "ENGINE_SOCKET": str(self.folder / "s")}
        (self.folder / "models").write_text(json.dumps(
            {"noise": [str(p) for p in NOISE], "shots": {"one_of": SHOTS}}))
        self.machines = [json.loads(self._vx("machine", "boot", program))["id"]
                         for program in programs]

    def _vx(self, *words: str) -> str:
        return subprocess.run([VX, *words], env=self.environment, check=True,
                              capture_output=True, text=True).stdout

    def engine(self, *more: str) -> subprocess.Popen:
        """Starts the engine on this run, with `more` options. A second call goes on from the first."""
        group = [word for machine in self.machines for word in ("--machine", machine)]
        return subprocess.Popen(
            [sys.executable, "-m", self.module, "explore", "--ledger", str(self.ledger),
             *group, "--models", str(self.folder / "models"),
             "--socket", str(self.folder / "s"), "--vx", VX, "--parallel", "4", *more],
            cwd=ROOT, env=self.environment, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True)

    def finish(self, *more: str) -> dict:
        """Runs the engine to its end, and returns the totals that it printed."""
        out, said = self.engine(*more).communicate(timeout=60)
        if not out:
            raise AssertionError(said)
        return json.loads(out)

    def worlds(self) -> dict[str, dict]:
        """The exported record of each world, by its name."""
        lines = subprocess.run([sys.executable, "-m", "engine", "export", "--ledger",
                                str(self.ledger)], cwd=ROOT, check=True, capture_output=True,
                               text=True).stdout.splitlines()
        return {world["world"]: world for world in map(json.loads, lines)}

    def has(self, world: str) -> bool:
        """Whether the ledger has this world by now. Its tables may still be being made."""
        try:
            return world in self.worlds()
        except subprocess.CalledProcessError:
            return False

    def report(self) -> dict:
        """The totals as `engine report` reads them from the ledger."""
        return json.loads(subprocess.run(
            [sys.executable, "-m", "engine", "report", "--ledger", str(self.ledger)],
            cwd=ROOT, check=True, capture_output=True, text=True).stdout)

    def left(self) -> dict:
        """The machines, points and disks that the simulated cluster has now."""
        return json.loads((self.folder / "things").read_text())

    def close(self) -> None:
        for machine in self.left()["machine"]:
            with contextlib.suppress(ProcessLookupError):  # its program had ended
                os.kill(machine["pid"], signal.SIGKILL)
        self._folder.cleanup()


class Explore(unittest.TestCase):
    def begin(self, *programs: str, late: float = 0) -> Run:
        run = Run(*programs, late=late)
        self.addCleanup(run.close)
        return run

    def test_two_even_measurements_make_four_worlds(self) -> None:
        run = self.begin("two_halves")
        result = run.finish()
        self.assertEqual((result["failed"], result["passed"], result["unknown"]), ("0", "1", "0"))
        ends = {name for name, world in run.worlds().items() if world["state"] == "passed"}
        self.assertEqual(ends, {"root:0.0", "root:0.1", "root:1.0", "root:1.1"})
        self.assertEqual(run.left(), {"machine": [], "point": [], "disk": []})

    def test_a_machine_that_is_slow_to_stop_is_removed_in_the_end(self) -> None:
        run = self.begin("two_halves")
        run.environment["FAKE_BUSY"] = "4"
        self.assertEqual(run.finish()["passed"], "1")
        self.assertEqual(run.left(), {"machine": [], "point": [], "disk": []})

    def test_machines_of_a_lost_server_are_removed_without_its_word(self) -> None:
        run = self.begin("two_halves")
        # Each copy is on a lost server, so `machine stop` never answers.
        run.environment["FAKE_LOST"] = "1"
        self.assertEqual(run.finish()["passed"], "1")
        self.assertEqual(run.left(), {"machine": [], "point": [], "disk": []})

    def test_a_disk_that_a_lost_server_holds_does_not_undo_the_run(self) -> None:
        run = self.begin("two_halves")
        run.finish()
        things = run.left()
        # The name that the engine gives to a disk of this ledger.
        mine = f"qf-{hashlib.sha256(str(run.ledger.resolve()).encode()).hexdigest()[:8]}-left"
        for name in (mine, "of somebody else"):
            things["disk"].append({"id": name, "name": name})
        (run.folder / "things").write_text(json.dumps(things))
        cleared = self.clear(run, FAKE_HELD="1")
        self.assertEqual(cleared.returncode, 0, cleared.stderr)
        self.assertIn(f"still holds {mine}", cleared.stderr)
        self.assertEqual(self.clear(run).returncode, 0)
        self.assertEqual([disk["id"] for disk in run.left()["disk"]], ["of somebody else"])

    def test_a_world_starts_again_from_a_new_disk_when_a_lost_server_holds_its_own(self) -> None:
        run = self.begin("two_halves")
        with unittest.mock.patch.dict(os.environ, run.environment | {"FAKE_HELD": "held"}):
            cluster = Cluster("x", VX)
            point = cluster.capture(run.machines[0], "root")
            things = run.left()
            things["disk"].append({"id": "held", "name": cluster._name("root:1")})
            (run.folder / "things").write_text(json.dumps(things))
            machine = cluster.fork(point, "root:1", again=True)
        (started,) = [found for found in run.left()["machine"] if found["id"] == machine]
        self.assertNotEqual(started["disk"], "held")

    def test_a_start_that_failed_for_another_reason_takes_no_second_disk(self) -> None:
        run = self.begin("two_halves")
        with unittest.mock.patch.dict(os.environ, run.environment | {"FAKE_ROOM": "1"}):
            cluster = Cluster("x", VX)
            point = cluster.capture(run.machines[0], "root")
            for again in (False, True, True):
                with self.assertRaises(NoRoom):
                    cluster.fork(point, "root:1", again)
                self.assertEqual(len(run.left()["disk"]), 1, again)
            (disk,) = run.left()["disk"]
            os.environ["FAKE_ROOM"] = "2"
            machine = cluster.fork(point, "root:1", again=True)
        (started,) = [found for found in run.left()["machine"] if found["id"] == machine]
        self.assertEqual(started["disk"], disk["id"])

    def test_a_world_that_starts_over_is_saved_anew(self) -> None:
        run = self.begin("two_halves")
        run.environment["FAKE_SLOW"] = "2"  # the save of root:1, the first world that can start over
        result = run.finish(*SILENT)
        self.assertEqual((result["passed"], result["unknown"]), ("1", "0"))
        self.assertEqual(run.left(), {"machine": [], "point": [], "disk": []})

    def test_that_test_notices_an_engine_that_uses_the_failed_save(self) -> None:
        """The engine with the planted fault of reused.py must lose half of the chance."""
        run = self.begin("two_halves")
        run.module = "engine.tests.reused"
        run.environment["FAKE_SLOW"] = "2"
        self.assertEqual(run.finish(*SILENT)["unknown"], "1/2")

    def test_a_save_is_found_again_for_its_own_machine_only(self) -> None:
        run = self.begin("two_halves", "two_halves")
        with unittest.mock.patch.dict(os.environ, run.environment):
            # Each save has a new `Cluster`, as when an engine was killed and a new one goes on.
            first, again, other = (Cluster("x", VX).capture(machine, "root:1")
                                   for machine in (*run.machines[:1] * 2, run.machines[1]))
        self.assertEqual(first, again)
        self.assertNotEqual(first, other)
        self.assertEqual({point["id"]: point["of"] for point in run.left()["point"]},
                         dict(zip((first, other), run.machines, strict=True)))

    def test_a_failed_save_makes_way_for_another_of_the_same_machine(self) -> None:
        run = self.begin("two_halves")
        with unittest.mock.patch.dict(os.environ, run.environment):
            cluster = Cluster("x", VX)
            failed = cluster.capture(run.machines[0], "root")
            things = run.left()
            things["point"][0]["state"] = "failed"
            (run.folder / "things").write_text(json.dumps(things))
            with self.assertRaisesRegex(ClusterError, "never becomes ready"):
                cluster.capture(run.machines[0], "root")
            self.assertNotEqual(cluster.capture(run.machines[0], "root"), failed)
        self.assertEqual(len(run.left()["point"]), 1)

    def clear(self, run: Run, **more: str) -> subprocess.CompletedProcess:
        """Runs `engine clear`, which removes what is left of this run."""
        return subprocess.run([sys.executable, "-m", "engine", "clear", "--ledger", str(run.ledger), "--vx", VX],
                              cwd=ROOT, env=run.environment | more, capture_output=True, text=True, timeout=50)

    def test_a_failed_world_can_keep_its_machine(self) -> None:
        run = self.begin("noisy")
        result = run.finish("--keep-failed", "1")
        self.assertEqual(result["unknown"], "0")
        left = run.left()
        self.assertEqual([len(left[kind]) for kind in ("machine", "disk", "point")], [1, 1, 0])
        self.assertEqual(self.clear(run).returncode, 0)
        self.assertEqual(run.left(), left)
        (kept,) = left["machine"]
        self.assertTrue(kept["name"].startswith("kept-"))
        with contextlib.closing(sqlite3.connect(run.ledger)) as ledger:
            (state,) = ledger.execute("SELECT state FROM worlds JOIN machines ON world = name"
                                      " WHERE machine LIKE ?", (kept["id"] + "%",)).fetchone()
        self.assertEqual(state, "failed")

    def test_a_kept_machine_stays_when_the_run_goes_on(self) -> None:
        run = self.begin("noisy")
        run.finish("--keep-failed", "1", "--worlds", "6")
        (kept,) = [found for found in run.left()["machine"] if found["name"].startswith("kept-")]
        run.finish("--keep-failed", "1", "--worlds", "7")
        self.assertIn(kept["id"], [found["id"] for found in run.left()["machine"]])

    def test_a_server_without_room_makes_worlds_wait(self) -> None:
        run = self.begin("noisy")
        run.environment["FAKE_ROOM"] = "2"
        self.assertEqual(run.finish()["unknown"], "0")

    def test_a_world_too_large_for_any_server_is_given_up(self) -> None:
        run = self.begin("two_halves")
        run.environment["FAKE_ROOM"] = "0"
        self.assertEqual(run.finish("--world-seconds", "2")["unknown"], "3/4")

    def test_a_failure_has_its_exact_chance(self) -> None:
        result = self.begin("uneven").finish()
        self.assertEqual((result["failed"], result["unknown"]), ("1/6", "0"))

    def test_a_copy_that_asks_before_the_engine_knows_it_is_not_split(self) -> None:
        run = self.begin("two_halves", late=0.5)
        self.assertEqual(run.finish()["passed"], "1")
        self.assertEqual(len(run.worlds()), 7)

    def test_a_draw_is_bounded_from_part_of_its_patterns(self) -> None:
        result = self.begin("noisy").finish("--worlds", "7")
        none, one = Fraction(9, 10) ** 4, Fraction(1, 10) * Fraction(9, 10) ** 3
        two = Fraction(1, 100) * Fraction(81, 100)
        self.assertEqual(Fraction(result["passed"]), none + 4 * one)
        self.assertEqual(Fraction(result["failed"]), 2 * two)
        # All that pass have run, so the upper bound is the exact rate.
        exact = 1 - none - 4 * one
        self.assertLess(Fraction(result["failed"]), exact)
        self.assertEqual(Fraction(result["failed"]) + Fraction(result["unknown"]), exact)

    def test_a_table_of_recorded_shots_is_run_through(self) -> None:
        result = self.begin("recorded").finish()
        self.assertEqual((result["failed"], result["passed"], result["unknown"]),
                         ("1/10", "9/10", "0"))

    def test_nothing_is_left_when_the_last_outcome_ends_before_more_are_asked_for(self) -> None:
        run = self.begin("recorded")  # one at a time: then nobody asks for a fourth outcome
        self.assertEqual(run.finish("--parallel", "1")["unknown"], "0")
        self.assertEqual(run.left(), {"machine": [], "point": [], "disk": []})

    def test_a_run_cut_short_goes_on_to_the_exact_answer(self) -> None:
        run = self.begin("noisy")
        run.finish("--worlds", "3")
        # The first machine has ended, so further worlds can only start from the saved point.
        result = run.finish("--worlds", "100")
        self.assertEqual(Fraction(result["failed"]), 1 - Fraction(9, 10) ** 4
                         - 4 * Fraction(1, 10) * Fraction(9, 10) ** 3)
        self.assertEqual(result["unknown"], "0")
        self.assertEqual(run.left(), {"machine": [], "point": [], "disk": []})

    def test_a_world_with_no_verdict_is_unknown_not_passed(self) -> None:
        run = self.begin("mute")
        result = run.finish(*SILENT_IF_ONCE)
        self.assertEqual((result["passed"], result["unknown"]), ("1/2", "1/2"))
        # So an export says it: the world has no verdict.
        self.assertEqual(run.worlds()["root:1"]["state"], "running")

    def test_an_unknown_error_model_is_refused(self) -> None:
        run = self.begin("lost")
        self.assertEqual(run.finish()["unknown"], "1")
        self.assertIn("no such model", run.worlds()["root"]["note"])

    def test_a_program_that_never_stops_asking_is_ended(self) -> None:
        run = self.begin("endless")
        self.assertEqual(run.finish("--depth", "3")["unknown"], "1")
        self.assertEqual(len(run.worlds()), 1 + 2 + 4 + 8)
        self.assertEqual(run.left(), {"machine": [], "point": [], "disk": []})

    def test_a_verdict_that_comes_again_counts_once(self) -> None:
        run = self.begin("uneven")
        result = run.finish("--repeat", "2")
        self.assertEqual((result["failed"], result["passed"]), ("1/6", "5/6"))
        self.assertEqual(run.left(), {"machine": [], "point": [], "disk": []})

    def test_repeats_do_not_use_up_the_worlds(self) -> None:
        result = self.begin("noisy").finish("--repeat", "1", "--worlds", "7")
        self.assertEqual(result["worlds"]["passed"] + result["worlds"]["failed"], 7)

    def test_a_world_that_changes_its_verdict_is_unknown(self) -> None:
        for program in ("flaky", "fickle"):
            with self.subTest(program):
                self.assertEqual(self.begin(program).finish()["unknown"], "0")
                run = self.begin(program)
                result = run.finish("--repeat", "1")
                self.assertEqual((result["passed"], result["unknown"]), ("1/2", "1/2"))
                self.assertEqual(run.worlds()["root:1"]["state"], "unstable")

    def test_an_engine_killed_at_any_moment_loses_and_repeats_no_world(self) -> None:
        """SEED repeats the moments of the kills. With an odd seed each verdict must come twice."""
        seed = int(os.environ.get("SEED", random.randrange(1 << 32)))
        chance = random.Random(seed)
        with self.subTest(seed=seed):
            run = self.begin("noisy")
            for _ in range(12):
                engine = run.engine("--repeat", str(seed % 2))
                time.sleep(chance.uniform(0.05, 0.8))
                engine.kill()
                engine.communicate()
            result = run.finish("--repeat", str(seed % 2))
            self.assertEqual(result["unknown"], "0")
            self.assertEqual(Fraction(result["failed"]), 1 - Fraction(9, 10) ** 4
                             - 4 * Fraction(1, 10) * Fraction(9, 10) ** 3)
            self.assertEqual(len(run.worlds()), 17)  # the root and 16 patterns of four errors
            self.assertEqual(run.left(), {"machine": [], "point": [], "disk": []})
