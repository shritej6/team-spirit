"""What a script says to a wrong argument, a missing tool or a machine that is not there.

It must print one clear line and end with an exit code other than 0, before it makes
anything. Most tests go through all scripts of the folder, so a new one is tested too.
"""
import os
import re
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from stage import ROOT, Stage  # noqa: E402

# All scripts but those that others only read in, which have no arguments of their own.
SCRIPTS = [path for path in sorted((ROOT / "scripts").glob("*.sh")) if not path.read_text().startswith("# Source this file")]


class Arguments(Stage):
    def one_line(self, code, said):
        self.assertNotEqual(code, 0)
        self.assertEqual(len(said.strip().splitlines()), 1, said)
        self.assertNotIn("Traceback", said)

    def test_a_part_that_does_not_exist_is_no_pass(self):
        done = subprocess.run(["bash", "scripts/test-recovery.sh", "/dev/null", "/dev/null/out", "lose"],
                              cwd=ROOT, capture_output=True, text=True, check=False, timeout=20)
        self.assertEqual((done.returncode, done.stdout), (2, ""))
        self.assertIn("no part lose", done.stderr)

    def test_too_few_arguments_give_the_usage_and_nothing_begins(self):
        """Each script is run with one argument less than it asks for."""
        asked = [path for path in SCRIPTS if "[ $# -ge " in path.read_text()]
        self.assertGreater(len(asked), 30)
        for path in asked:
            least = int(re.search(r"\[ \$# -ge (\d)", path.read_text())[1])
            with self.subTest(path.name):
                code, _, said = self.run_it(path.name, *["x"] * (least - 1))
                self.one_line(code, said)
                self.assertEqual(code, 2)
                self.assertRegex(said, rf"usage: .*{re.escape(path.name)} ")
        self.assertFalse((self.folder / "calls").exists())

    def test_every_argument_that_a_script_needs_is_asked_for(self):
        """`${1:?name}` alone gives an error of the shell and no usage. So a script that has it
        must count its arguments too."""
        for path in SCRIPTS:
            text = path.read_text()
            if re.search(r"\$\{1:\?(?!usage: )", text):
                self.assertIn("[ $# -ge ", text, path.name)

    def test_no_cluster_and_no_tool_are_said_plainly(self):
        """PATH first has neither `vx` nor `jq`, and then gets one after the other. Then a copy
        of the script runs in a repository where no cluster was ever set up."""
        empty = self.folder / "empty"
        empty.mkdir()
        for name in ("bash", "env", "dirname", "git"):
            (empty / name).symlink_to(subprocess.check_output(["/usr/bin/which", name], text=True).strip())
        for tool in ("vx", "jq"):
            code, _, said = self.run_it("drop-kept.sh", PATH=str(empty))
            self.one_line(code, said)
            self.assertIn(f"{tool} is not installed", said)
            (empty / tool).symlink_to("/usr/bin/true")
        copy = self.folder / "copy"
        (copy / "scripts").mkdir(parents=True)
        for name in ("drop-kept.sh", "env.sh"):
            (copy / "scripts" / name).write_bytes((ROOT / "scripts" / name).read_bytes())
        subprocess.run(["git", "init", "-q", copy], check=True)
        done = subprocess.run(["bash", copy / "scripts/drop-kept.sh"], capture_output=True, text=True, env={**self.env, "VIRTAX_API_KEY": ""})
        self.one_line(done.returncode, done.stderr)
        self.assertIn("no cluster", done.stderr)

    def test_a_cluster_that_does_not_answer_is_no_success(self):
        self.plan("fail", "machine list 1")
        self.one_line(*self.run_it("drop-kept.sh")[::2])

    def test_a_file_that_is_not_there_is_named_before_anything_is_made(self):
        for words, name in (((self.folder / "no.ko", "demo/vote/program.sh"), "no.ko"), ((self.folder / "qpu.ko", "no.sh"), "no.sh")):
            code, _, said = self.run_it("start-machine.sh", "m", *words)
            self.one_line(code, said)
            self.assertIn(name, said)
        self.assertEqual(self.there(), self.others)

    def test_a_machine_that_is_not_there_is_named(self):
        (self.folder / "out").mkdir()
        code, _, said = self.run_it("explore.sh", "machine-99", self.folder / "out", "run")
        self.assertNotEqual(code, 0)
        self.assertIn("no such machine", said)

    def test_python_tools_say_one_line(self):
        for words, why in ((["scripts/compare-order.py", "/no"], "cannot compare"), (["-m", "app.export", "/dev/null/x.html"], "cannot be written"),
                           (["-m", "app", "--runs", "/dev/null/x"], "cannot use the folder"), (["-m", "app.released", "x"], "usage"),
                           (["-m", "checker", "/no"], "cannot check")):
            with self.subTest(words):
                done = subprocess.run([sys.executable, *words], cwd=ROOT, capture_output=True, text=True, timeout=60,
                                      env={**os.environ, "COLUMNS": "200"})
                self.one_line(done.returncode, done.stderr.rpartition("\napp: ")[2])
                self.assertIn(why, done.stderr)


if __name__ == "__main__":
    unittest.main()
