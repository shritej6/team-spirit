"""What the checked program may do to the computer that checks it, and which worlds are repeated."""
import json
import os
import subprocess
import sys
import tempfile
import time
import tracemalloc
import unittest
from fractions import Fraction
from pathlib import Path

from checker import run
from checker.replay import Mismatch

ROOT = Path(__file__).resolve().parents[2]
VERDICT = {"cmd": "VERDICT", "result": "pass"}
COIN = ({"cmd": "RESET", "qubits": 1}, {"cmd": "GATE", "gate": "H", "qubits": [0]}, {"cmd": "MEASURE", "qubit": 0})


def row(world, parent, answer, p, state):
    return json.dumps({"world": world, "parent": parent, "answer": answer, "p": p, "state": state, "note": ""})


def says(*requests):
    """A program that sends these requests, and reads each reply."""
    return "import sys\n" + "".join(f"print({json.dumps(json.dumps(one))}, flush=True); input()\n" for one in requests)


class Repeating(unittest.TestCase):
    def check(self, rows, *programs, options=()):
        """Runs the checker as a command. Returns its exit code and its JSON."""
        with tempfile.TemporaryDirectory() as folder:
            records = Path(folder) / "records"
            records.write_text("\n".join(rows) + "\n")
            words = [word for program in programs for word in ("--", sys.executable, "-c", program)]
            done = subprocess.run([sys.executable, "-m", "checker", "--json", *options, str(records), *words],
                                  cwd=ROOT, capture_output=True, text=True, timeout=60)
        return done.returncode, json.loads(done.stdout)

    def test_a_verdict_does_not_hide_an_answer_that_is_still_to_be_compared(self):
        rows = [row("root", None, None, "1", "running"), row("root:0", "root", "0", "1/3", "passed")]  # it is 1/2
        code, _ = self.check(rows, says(VERDICT), says(*COIN), options=["--group"])
        self.assertEqual(code, 1)

    def test_only_failed_repeats_the_failed_world_and_no_other(self):
        rows = [row("root", None, None, "1", "running"), row("root:0", "root", "0", "1/2", "passed"),
                row("root:1", "root", "1", "1/2", "failed")]
        # One program differs on the failed world, the other one on the passed world.
        for result, differs in (("pass", ["root:1"]), ("fail", [])):
            with self.subTest(result):
                code, said = self.check(rows, says(*COIN, {**VERDICT, "result": result}), options=["--only-failed"])
                self.assertEqual((code, said.get("differs", [])), (int(bool(differs)), differs))

    def test_a_run_without_any_verdict_is_not_called_repeated(self):
        for options in ([], ["--only-failed"]):
            with self.subTest(options):
                code, said = self.check([row("root", None, None, "1", "running")], says(VERDICT), options=options)
                self.assertEqual((code, [one["kind"] for one in said["problems"]]), (2, ["input"]))

    def test_only_failed_agrees_when_all_worlds_passed(self):
        code, said = self.check([row("root", None, None, "1", "passed")], says(VERDICT), options=["--only-failed"])
        self.assertEqual((code, said["ok"], said["repeated"]), (0, True, 0))


class Harm(unittest.TestCase):
    def once(self, program):
        """Runs one program once. Returns its verdict or the Mismatch."""
        return run.run_once(run.Setup([[sys.executable, "-c", program]], {}, Fraction(0)), [])[0]

    def test_a_child_of_the_checked_program_is_stopped(self):
        with tempfile.TemporaryDirectory() as folder:
            mark = Path(folder) / "pid"
            program = ("import subprocess\nchild = subprocess.Popen(['sleep', '30'], stdin=-3, stdout=-3, stderr=-3)\n"
                       f"open({str(mark)!r}, 'w').write(str(child.pid))\n" + says(VERDICT))
            self.assertEqual(self.once(program), "passed")
            time.sleep(0.2)
            with self.assertRaises(ProcessLookupError):
                os.kill(int(mark.read_text()), 9)

    def test_a_line_without_an_end_does_not_fill_the_memory(self):
        tracemalloc.start()
        self.addCleanup(tracemalloc.stop)
        found = self.once("import sys\nfor _ in range(40): sys.stdout.write('x' * 1_000_000)\nsys.stdout.flush()")
        self.assertIsInstance(found, Mismatch)
        self.assertEqual(found.kind, "output")
        self.assertIn("longer than", str(found))
        self.assertLess(tracemalloc.get_traced_memory()[1], 12_000_000)

    def test_a_line_as_long_as_the_engine_takes_is_read(self):
        empty = len(json.dumps({**VERDICT, "note": ""})) + 1  # with the end of the line
        for more, ends in ((0, "passed"), (1, "output")):
            with self.subTest(more):
                found = self.once(f"import json\nprint(json.dumps({{**{VERDICT}, 'note': 'x' * {run.LONGEST - empty + more}}}))")
                self.assertEqual(getattr(found, "kind", found), ends)


if __name__ == "__main__":
    unittest.main()
