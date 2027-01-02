"""What the engine refuses to begin with, each time in one clear sentence.

It refuses a second engine on one ledger or one socket, a ledger that is not there or
is another file, and a machine that the ledger does not know. Commands that only read
must change nothing.
"""

import json
import os
import shutil
import signal
import subprocess
import sys
import time
import unittest
from pathlib import Path

from engine.tests.test_explore import ROOT, SILENT, Run


class Start(unittest.TestCase):
    def begin(self, program: str) -> Run:
        run = Run(program)
        self.addCleanup(run.close)
        return run

    def command(self, name: str, run: Run, *more: str) -> subprocess.CompletedProcess:
        """Runs one command of the engine, such as `report`, on the ledger of the run."""
        return subprocess.run([sys.executable, "-m", "engine", name, "--ledger", str(run.ledger), *more],
                              cwd=ROOT, env=run.environment, capture_output=True, text=True, timeout=60)

    def refused(self, code: int, said: str, *words: str) -> None:
        """The exit code is 2, and the one line that was said has these words."""
        self.assertEqual(code, 2, said)
        self.assertEqual(len(said.splitlines()), 1, said)
        for word in words:
            self.assertIn(word, said)

    def running(self, *more: str, program: str = "mute") -> tuple[Run, subprocess.Popen]:
        """An engine at work. It has recorded root:1, whose copy gives no verdict yet."""
        run = self.begin(program)
        engine = run.engine(*more)
        self.addCleanup(engine.communicate)
        self.addCleanup(engine.kill)
        until = time.monotonic() + 30
        while not run.has("root:1"):
            self.assertLess(time.monotonic(), until)
            time.sleep(0.05)
        return run, engine

    def test_a_second_engine_on_a_ledger_is_refused_and_harms_nothing(self) -> None:
        run, first = self.running(program="patient")  # it runs until the file `go` is there
        second = run.engine()
        _, said = second.communicate(timeout=30)
        self.refused(second.returncode, said, "another engine", str(run.ledger))
        cleared = self.command("clear", run, "--vx", "none", "--socket", str(run.folder / "s"))
        self.refused(cleared.returncode, cleared.stderr, "another engine")
        (run.folder / "go").touch()
        out, said = first.communicate(timeout=60)
        self.assertEqual(json.loads(out)["passed"], "1", said)
        self.assertNotIn("Traceback", said)
        self.assertEqual([file.name for file in run.folder.iterdir() if "lock" in file.name], ["lock"])

    def test_an_engine_that_was_killed_holds_the_ledger_no_more(self) -> None:
        run, first = self.running()
        first.send_signal(signal.SIGKILL)
        first.wait()
        self.assertEqual(run.finish(*SILENT)["passed"], "1/2")

    def test_an_engine_of_another_ledger_does_not_take_the_socket(self) -> None:
        run, _ = self.running()
        run.ledger = run.folder / "other.db"
        second = run.engine()
        try:
            _, said = second.communicate(timeout=30)
        except subprocess.TimeoutExpired:
            second.kill()
            second.communicate()
            self.fail("the second engine was not refused: it goes on")
        self.refused(second.returncode, said, "another engine", str(run.folder / "s"))

    def test_a_ledger_that_is_not_there_is_not_made_up(self) -> None:
        run = self.begin("two_halves")
        for name in ("report", "export", "convergence", "explore"):
            with self.subTest(name):
                done = self.command(name, run)
                self.refused(done.returncode, done.stderr, "there is no ledger", str(run.ledger))
                self.assertEqual(done.stdout, "")
                self.assertFalse(run.ledger.exists())

    def test_a_file_that_is_no_ledger_is_said_to_be_none(self) -> None:
        run = self.begin("two_halves")
        for holds in (b"", b"some words that are no database at all" * 40):
            run.ledger.write_bytes(holds)
            for name in ("report", "export", "convergence"):
                with self.subTest(name, holds=holds[:4]):
                    done = self.command(name, run)
                    self.refused(done.returncode, done.stderr, "no ledger")
            self.assertEqual(run.ledger.read_bytes(), holds)

    def test_another_machine_than_the_ledger_began_with_is_refused(self) -> None:
        run = self.begin("two_halves")
        run.finish("--worlds", "1")
        mine = run.machines
        other = json.loads(run._vx("machine", "boot", "two_halves"))["id"]
        run.machines = [other]
        engine = run.engine()
        _, said = engine.communicate(timeout=60)
        self.refused(engine.returncode, said, other, str(run.ledger))
        for run.machines in (mine, []):  # with its own machine, or none named, it goes on
            self.assertIn("passed", run.finish("--worlds", "2")["worlds"])

    def test_reading_a_ledger_changes_nothing_of_it(self) -> None:
        """A recorded ledger has a checksum, and may be older than this engine."""
        run = self.begin("two_halves")
        for old in sorted((ROOT / "results/app").glob("*/run.db"))[:2]:
            recorded = Path(shutil.copy(old, run.ledger))
            before, beside = recorded.read_bytes(), sorted(os.listdir(run.folder))
            for name in ("report", "export", "convergence"):
                done = subprocess.run([sys.executable, "-m", "engine", name, "--ledger", str(recorded)],
                                      cwd=ROOT, capture_output=True, text=True, timeout=60)
                self.assertEqual(done.returncode, 0, done.stderr)
            self.assertEqual(recorded.read_bytes(), before)
            self.assertEqual(sorted(os.listdir(run.folder)), beside)


if __name__ == "__main__":
    unittest.main()
