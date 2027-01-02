"""Tests scripts/running-programs.py with a stand-in for /proc: a program of another build,
a program that does not run and a damaged folder must each be refused."""
import contextlib
import importlib.util
import io
import json
import tempfile
import unittest
import unittest.mock
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
# The name of the script has a hyphen, so `import` cannot load it.
SPEC = importlib.util.spec_from_file_location("running_programs", ROOT / "scripts/running-programs.py")
programs = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(programs)
MUST = "virtax-control,virtax-worker"


class OneBuild(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name).resolve()
        for name in ("ours", "proc", "stock"):
            (self.home / name).mkdir()
        for name in programs.PROGRAMS:
            (self.home / "ours" / name).write_text(f"our {name}")
            (self.home / "stock" / name).write_text(f"stock {name}")
        sums = {name: programs.sha256(self.home / "ours" / name) for name in programs.PROGRAMS}
        (self.home / "ours/build.json").write_text(json.dumps({"programs": sums}))
        self.runs(10, "ours/virtax-control")
        self.runs(11, "ours/virtax-worker")

    def runs(self, number, program):
        process = self.home / "proc" / str(number)
        process.mkdir()
        (process / "exe").symlink_to(self.home / program)

    def refusal(self):
        """What the script says when it refuses, or nothing when it does not."""
        words = ["x", str(self.home / "ours"), "--must", MUST, "--proc", str(self.home / "proc")]
        with unittest.mock.patch("sys.argv", words), contextlib.redirect_stdout(io.StringIO()):
            try:
                programs.main()
            except SystemExit as end:
                return str(end.code)
        return ""

    def test_one_build_is_taken(self):
        (self.home / "proc/self").mkdir()
        (self.home / "proc/12").mkdir()  # a thread of the kernel has no program
        self.assertEqual(self.refusal(), "")

    def test_one_stock_worker_is_refused(self):
        self.runs(12, "stock/virtax-worker")
        self.assertIn("process 12 runs another virtax-worker", self.refusal())

    def test_a_stock_program_that_was_kept_aside_is_refused(self):
        (self.home / "stock/virtax-vmm").rename(self.home / "stock/virtax-vmm.stock")
        self.runs(12, "stock/virtax-vmm.stock")
        self.assertIn("process 12 runs another virtax-vmm", self.refusal())

    def test_a_program_that_does_not_run_is_refused(self):
        (self.home / "proc/11/exe").unlink()
        self.assertIn("virtax-worker does not run", self.refusal())

    def test_a_folder_with_a_foreign_file_is_refused(self):
        (self.home / "ours/virtax-ingress").write_text("another")
        self.assertIn("virtax-ingress in the folder is not", self.refusal())


if __name__ == "__main__":
    unittest.main()
