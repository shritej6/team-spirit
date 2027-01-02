"""A script that fails or is stopped removes what it made, and nothing else.

The real scripts run on the simulated cluster of stage.py. Each test lets one call fail
or hang, or sends a signal, and then looks at what is still there.
Run: python3 -m unittest discover -s scripts/tests
"""
import json
import signal
import subprocess
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # also when the tests begin elsewhere
from stage import ROOT, Stage, alive  # noqa: E402 - needs the path

# A Mac has Bash 3.2.
OLD_BASH = subprocess.run(["bash", "-c", "echo $BASH_VERSINFO"], capture_output=True, text=True).stdout.startswith("3")


class StartMachine(Stage):
    """start-machine.sh, which makes a disk and a machine, and keeps both when all went well."""

    def start(self, **env):
        return self.run_it("start-machine.sh", "m", self.folder / "qpu.ko", "demo/vote/program.sh", **env)

    def test_a_machine_that_started_stays(self):
        code, out, said = self.start()
        self.assertEqual((code, said), (0, ""))
        self.assertEqual(self.there(), [*self.others, "disk-3", "machine-4"])
        self.assertEqual(out, "machine-4\n")

    def test_a_machine_in_which_the_driver_makes_no_device_is_a_failure(self):
        self.plan("device", "/dev/null")  # a device, as the driver's own
        self.assertEqual(self.start()[0], 0)
        before = self.there()
        self.plan("device", str(self.folder / "nothing"))
        code, _, said = self.start()
        self.assertNotEqual(code, 0)
        self.assertIn("no /dev/qpu0", said)
        self.assertEqual(self.there(), before)

    def test_a_failure_at_any_step_leaves_only_what_was_there(self):
        for call in ("disk from-image 1", "disk wait 1", "machine create 1", "machine exec 1", "machine exec 5"):
            with self.subTest(call):
                (self.folder / "calls").unlink(missing_ok=True)
                self.plan("fail", call)
                code, _, said = self.start()
                self.assertNotEqual(code, 0)
                self.assertIn("planned", said)
                self.assertEqual(self.there(), self.others)

    def test_ctrl_c_while_something_is_made_leaves_nothing(self):
        for call in ("disk from-image 1", "machine create 1", "machine exec 2"):
            with self.subTest(call):
                for name in ("calls", "hangs"):
                    (self.folder / name).unlink(missing_ok=True)
                self.plan("hang", call)
                process = self.begin("start-machine.sh", "m", self.folder / "qpu.ko", "demo/vote/program.sh")
                self.until("hangs")
                self.assertEqual(self.stop(process)[0], 130)
                self.assertEqual(self.there(), self.others)

    def test_the_disk_of_the_caller_is_the_caller_s_to_remove(self):
        self.plan("fail", "machine exec 1")
        code, _, _ = self.start(BOOT_DISK="disk-1")
        self.assertNotEqual(code, 0)
        self.assertEqual(self.there(), self.others)

    def test_what_could_not_be_removed_is_named(self):
        self.plan("fail", "machine exec 1")
        tool = self.folder / "tools/vx"
        # The stand-in for `vx` now refuses each `disk remove`.
        tool.write_text(tool.read_text().replace("\n", '\n[ "$1 $2" != "disk remove" ] || { echo "error: held" >&2; exit 1; }\n', 1))
        self.assertIn("left over: disk disk-3", self.start()[2])


class MakeDisk(Stage):
    """make-disk.sh, which needs a network and a machine for a time, and keeps only a disk."""

    def make(self):
        return self.run_it("make-disk.sh", "m", "image", "demo/vote", "true")

    def test_only_the_disk_stays(self):
        code, out, _ = self.make()
        self.assertEqual((code, out), (0, "disk-4\n"))
        self.assertEqual(self.there(), [*self.others, "disk-4"])

    def test_a_failure_at_any_step_leaves_only_what_was_there(self):
        for call in ("network create 1", "disk from-image 1", "disk wait 1", "machine create 1", "machine fs 1", "machine exec 2",
                     "machine stop 1", "machine remove 1", "network remove 1"):
            with self.subTest(call):
                (self.folder / "calls").unlink(missing_ok=True)
                self.plan("fail", call)
                self.assertNotEqual(self.make()[0], 0)
                self.assertEqual(self.there(), self.others)


class Made(Stage):
    """made.sh, which the other scripts read in. It does the removing."""

    @unittest.skipIf(OLD_BASH, "a Mac's old bash ends with 0 here")
    def test_a_name_that_was_never_set_ends_it_as_a_failure(self):
        script = 'set -euo pipefail; . scripts/made.sh; vx disk copy disk-1 "${MINE[@]}"; echo "$NOT_SET"'
        done = subprocess.run(["bash", "-c", script], cwd=ROOT, env=self.env, capture_output=True, text=True)
        self.assertNotEqual(done.returncode, 0)
        self.assertEqual(self.there(), self.others)


class Explore(Stage):
    """explore.sh with an engine that waits until it is stopped."""

    def begin_it(self):
        (self.folder / "out").mkdir(exist_ok=True)
        return self.begin("explore.sh", "machine-2", self.folder / "out", "run")

    def engine_pid(self):
        """Waits until the engine runs, and returns the number of its process."""
        return int(self.until("engine").split()[1])

    def test_a_stopped_script_stops_its_engine_as_a_person_does(self):
        """Whatever ends the script, the engine gets SIGINT. Only then can it note that a person
        stopped it."""
        for number, code in ((signal.SIGINT, 130), (signal.SIGTERM, 143), (signal.SIGHUP, 129)):
            with self.subTest(number):
                (self.folder / "engine").unlink(missing_ok=True)
                process = self.begin_it()
                pid = self.engine_pid()
                found, _, said = self.stop(process, number)
                self.assertEqual(found, code)
                self.assertFalse(alive(pid), "the engine runs on")
                self.assertIn("stopped by SIGINT", self.engine())
                self.assertIn("python3 -m engine clear --ledger", said)
                self.assertFalse((self.folder / "out/run.pid").exists())

    def test_an_engine_without_its_program_is_stopped(self):
        self.plan("fail", "machine exec 1")
        process = self.begin_it()
        said = process.communicate(timeout=40)[1]
        self.assertNotEqual(process.returncode, 0)
        self.assertIn("planned", said)
        if self.engine():  # it may have been stopped before it could note anything
            self.assertFalse(alive(self.engine_pid()), "the engine runs on")


class Explored(Stage):
    """explore.sh with an engine that ends by itself, and the real checker."""

    def explore(self, code=0, **totals):
        """Runs explore.sh. The engine exports two worlds, of which one failed, and says that half
        of the chance failed. `totals` has it say something else."""
        world = {"parent": None, "answer": None, "p": "1", "note": ""}
        worlds = [{**world, "world": "root", "state": "running"},
                  *({**world, "world": f"root:{answer}", "parent": "root", "answer": answer, "p": "1/2", "state": state}
                    for answer, state in (("0", "passed"), ("1", "failed")))]
        self.plan("ends", json.dumps({"code": code, "worlds": worlds,
                                      "totals": {"failed": "1/2", "passed": "1/2", "unknown": "0", **totals}}))
        (self.folder / "out").mkdir()
        return self.run_it("explore.sh", "machine-2", self.folder / "out", "run")

    def test_a_good_run_is_checked_and_its_copies_are_cleared(self):
        code, _, said = self.explore()
        self.assertEqual(code, 0, said)
        self.assertEqual(self.engine(), ["export run.db", "clear run.db"])
        self.assertEqual(json.loads((self.folder / "out/run.checked").read_text())["F"], "1/2")

    def test_totals_that_the_records_do_not_give_are_a_failure(self):
        code, _, said = self.explore(failed="0", passed="1")
        self.assertNotEqual(code, 0)
        self.assertIn("PROBLEM", said)

    def test_an_engine_that_failed_is_a_failure_also_when_its_records_are_right(self):
        self.assertNotEqual(self.explore(code=1)[0], 0)
        self.assertFalse((self.folder / "out/run.checked").exists())


class Tests(Stage):
    """test-split.sh and test-kills.sh, which start machines and run the engine on them."""

    def test_a_failure_after_a_machine_started_takes_it_too(self):
        for script in ("test-split.sh", "test-kills.sh"):
            with self.subTest(script):
                (self.folder / "calls").unlink(missing_ok=True)
                self.plan("fail", "machine exec 6")  # the program is told to begin
                self.assertNotEqual(self.run_it(script, self.folder / "qpu.ko")[0], 0)
                self.assertEqual(self.there(), self.others)

    def test_ctrl_c_stops_the_engine_and_clears_its_copies_and_machines(self):
        for script, words, ledger in (("test-split.sh", (), "right.db"), ("test-kills.sh", (0,), "kills.db")):
            with self.subTest(script):
                (self.folder / "engine").unlink(missing_ok=True)
                process = self.begin(script, self.folder / "qpu.ko", *words)
                pid = int(self.until("engine").split()[1])
                time.sleep(0.2)
                self.assertEqual(self.stop(process)[0], 130)
                self.assertFalse(alive(pid), "the engine runs on")
                self.assertIn(f"clear {ledger}", self.engine())
                self.assertEqual(self.there(), self.others)
                self.assertEqual(list((self.folder / "tmp").iterdir()), [])

    def test_a_run_of_the_app_that_fails_is_cleared_and_keeps_its_records(self):
        (self.folder / "out").mkdir()
        process = self.begin("run-program.sh", self.folder / "qpu.ko", self.folder / "out", "vote", "", 5, 1)
        self.until("engine")
        self.stop(process)
        self.assertIn("clear run.db", self.engine())
        self.assertEqual(self.there(), self.others)
        self.assertTrue((self.folder / "out/run.db").exists())


if __name__ == "__main__":
    unittest.main()
