"""What a failed machine or an app that was ended may not do to this server."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
import tracemalloc
import unittest
import unittest.mock
from pathlib import Path

from app import cluster
from app.cluster import ROOT
from app.runs import NotAllowed, Runs


class Output(unittest.TestCase):
    """The program in a failed machine wrote what is read here, and may have written anything."""

    def vx(self, program: str) -> None:
        """Puts a `vx` in the path that runs `program` in place of a machine's command."""
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        vx = Path(folder.name) / "vx"
        vx.write_text(f"#!{sys.executable}\nimport sys, time\n{program}\n")
        vx.chmod(0o755)
        path = unittest.mock.patch.dict(os.environ, {"PATH": f"{folder.name}:{os.environ['PATH']}"})
        path.start()
        self.addCleanup(path.stop)

    def test_much_output_does_not_fill_the_memory_and_its_end_is_kept(self) -> None:
        self.vx("for _ in range(40): sys.stdout.write('x' * 1_000_000)\nprint('the end\\x01/opt', end='')\nsys.exit(3)")
        tracemalloc.start()
        self.addCleanup(tracemalloc.stop)
        said = cluster.inside("m", "cat /log", "/")
        self.assertLess(tracemalloc.get_traced_memory()[1], 2_000_000)
        self.assertEqual((said["code"], said["folder"], len(said["output"])), (3, "/opt", cluster.MOST_TEXT))
        self.assertTrue(said["output"].endswith("xthe end"))

    def test_output_without_an_end_is_stopped_in_time(self) -> None:
        self.vx("while True: sys.stdout.write('x' * 1000)")
        began = time.monotonic()
        with unittest.mock.patch.object(cluster, "PATIENCE", 1), self.assertRaises(subprocess.TimeoutExpired):
            cluster.inside("m", "yes", "/")
        self.assertLess(time.monotonic() - began, 8)

    def test_letters_of_many_bytes_are_cut_whole(self) -> None:
        self.vx("sys.stdout.buffer.write('é'.encode() * 50_000 + b'\\x01/')")
        self.assertEqual(cluster.inside("m", "x", "/")["output"], "é" * cluster.MOST_TEXT)


class Restart(unittest.TestCase):
    """The app is ended while a run goes on, and begun again."""

    def setUp(self) -> None:
        made = tempfile.TemporaryDirectory()
        self.addCleanup(made.cleanup)
        self.root = Path(made.name)
        (self.root / "scripts").mkdir()
        self.go_on = self.root / "go-on"
        for name, value in (("ROOT", self.root), ("cluster.vx", lambda *_: {})):
            patch = unittest.mock.patch(f"app.runs.{name}", value)
            patch.start()
            self.addCleanup(patch.stop)

    def app(self) -> Runs:
        return Runs(self.root / "runs", self.root / "qpu.ko")

    def start(self, ending: str) -> tuple[subprocess.Popen, str]:
        """A run that another process starts, as the app before did. That process has ended."""
        script = self.root / "scripts/run-program.sh"
        script.write_text(f'#!/bin/sh\nwhile [ ! -e "{self.go_on}" ]; do sleep 0.05; done\n{ending}\n')
        script.chmod(0o755)
        self.addCleanup(self.go_on.touch)
        code = ("import pathlib, sys; from app import runs; runs.ROOT = pathlib.Path(sys.argv[1]);"
                "print(runs.Runs(runs.ROOT / 'runs', runs.ROOT / 'qpu.ko').start('teleport', 10, 1))")
        done = subprocess.run([sys.executable, "-c", code, self.root], cwd=ROOT, capture_output=True, text=True, timeout=20)
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout.strip()

    def about(self, name: str) -> dict:
        return json.loads((self.root / "runs" / name / "about.json").read_text())

    def until_noted(self, name: str) -> dict:
        until = time.monotonic() + 10
        while "failed_to_run" not in self.about(name):
            self.assertLess(time.monotonic(), until, "its end was never noted")
            time.sleep(0.05)
        return self.about(name)

    def test_a_run_that_outlived_the_app_goes_on_and_no_other_starts(self) -> None:
        name = self.start("true")
        after = self.app()
        self.assertEqual((after.active(), after.show(name)["active"]), (name, True))
        with self.assertRaisesRegex(NotAllowed, "a run is going on"):
            after.start("teleport", 10, 1)
        self.go_on.touch()
        self.until_noted(name)
        self.assertIsNone(after.active())

    def test_its_end_is_noted_and_only_the_checker_s_yes_makes_it_good(self) -> None:
        for ending, failed in (('echo "{}" >"$2/run.checked"', False), (': >"$2/run.checked"', True), ("exit 1", True)):
            with self.subTest(ending):
                self.go_on.unlink(missing_ok=True)
                name = self.start(ending)
                self.app()
                self.go_on.touch()
                self.assertIs(self.until_noted(name)["failed_to_run"], failed)
                time.sleep(1.1)  # names hold whole seconds

    def test_a_run_that_ended_while_there_was_no_app_is_noted_with_the_time_of_its_end(self) -> None:
        self.go_on.touch()
        name = self.start('echo "{}" >"$2/run.checked"; touch -t 202701010101 "$2/run.checked" "$2/output"')
        time.sleep(0.5)
        self.app()
        ended = self.until_noted(name)["ended"]
        self.assertEqual(time.strftime("%Y%m%d%H%M", time.localtime(ended)), "202701010101")


if __name__ == "__main__":
    unittest.main()
