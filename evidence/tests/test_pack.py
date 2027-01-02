"""Packages are made from real recorded runs, and refused when something is wrong."""
import contextlib
import io
import json
import shutil
import sqlite3
import sys

from evidence.__main__ import main
from evidence.checks import check

from .plant import PACKAGES, ROOT, RUNS, Planted


NOTED = ("--kind", "live", "--limit", "one server")


def run(*words):
    """The command line: its exit code, and what it printed."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main([str(word) for word in words])
    return code, out.getvalue() or err.getvalue()


class Pack(Planted):
    def copy_run(self, name):
        source = self.space / "run"
        shutil.copytree(next(RUNS.glob(f"{name}-*")), source)
        return source

    def script_run(self):
        """The fixed shield's run as scripts/explore.sh leaves it."""
        now, left = PACKAGES / "upgrade-now-1", self.space / "now"
        for name, ending in (("records.jsonl", "worlds"), ("models.json", "models"), ("steps.json", "steps")):
            shutil.copy(now / name, f"{left}.{ending}")
        (self.space / "now.json").write_text('{"failed": "0", "passed": "1", "unknown": "0"}')
        (self.space / "now.checked").write_text('{\n  "ok": true\n}')
        return left

    def test_every_recorded_run_of_the_app_can_be_packed(self):
        runs = [path.parent for path in RUNS.glob("*/about.json")]
        self.assertGreaterEqual(len(runs), 3)
        for source in runs:
            with self.subTest(source.name):
                folder = self.space / source.name
                code, said = run("pack", source, folder, "--where", "two servers", *NOTED)
                self.assertEqual(code, 0, said)
                self.assertTrue(check(folder, json.loads(said)["id"]).sound)
                self.assertNotIn("mch_", "".join(file.read_text() for file in folder.iterdir()))

    def test_a_run_of_the_scripts_gives_the_published_package(self):
        said = json.loads((PACKAGES / "upgrade-now-1/manifest.json").read_text())
        code, answer = run("pack", self.script_run(), self.space / "again", "--where", said["run"]["where"],
                           "--program", "upgrade", "--title", said["run"]["title"], "--link", said["run"]["link"], *NOTED)
        self.assertEqual(code, 0, answer)
        made = json.loads((self.space / "again/manifest.json").read_text())
        same = ("run", "totals", "files", "checks")
        self.assertEqual({name: made[name] for name in same}, {name: said[name] for name in same})

    def test_a_run_that_the_checker_did_not_agree_with_did_not_end_well(self):
        left = self.script_run()
        (self.space / "now.checked").write_text("")
        run("pack", left, self.space / "bad", "--where", "here", "--program", "upgrade", "--title", "x", *NOTED)
        self.assertIs(check(self.space / "bad").manifest["run"]["ended_well"], False)

    def test_nothing_is_written_when_a_secret_is_found(self):
        source = self.copy_run("upgrade-now")
        db = sqlite3.connect(source / "run.db")
        db.execute("UPDATE worlds SET note = note || ' mch_20025fda31a3faad6b66' WHERE name = 'root:3'")
        db.commit()
        db.close()
        code, said = run("pack", source, self.space / "secret", "--where", "here", *NOTED)
        self.assertEqual(code, 2)
        self.assertIn("nothing was written", said)
        self.assertFalse((self.space / "secret").exists())

    def test_an_old_package_is_never_overwritten(self):
        code, _ = run("pack", self.script_run(), self.folder, "--where", "here", "--program", "upgrade",
                      "--title", "x", *NOTED)
        self.assertEqual(code, 2)
        self.assertTrue(check(self.folder, self.id).sound)

    def test_what_is_wrong_with_the_command_is_said(self):
        self.assertEqual(run("pack", self.space / "none", self.space / "x", "--where", "here", *NOTED)[0], 2)
        code, said = run("pack", self.script_run(), self.space / "x", "--where", "here", "--program", "upgrade",
                         "--title", "x", "--commit", "HEAD", "--code", "no/such/file", *NOTED)
        self.assertEqual(code, 2)
        self.assertIn("no/such/file", said)


class Repeated(Planted):
    """An example of the checker (teleport.py), whose every future really runs again."""

    def setUp(self):
        super().setUp()
        records = [("root", None, None, "1", "running")]
        records += [(f"root:{a}", "root", str(a), "1/2", "running") for a in (0, 1)]
        records += [(f"root:{a}.{b}", f"root:{a}", str(b), "1/2", "passed") for a in (0, 1) for b in (0, 1)]
        keys = ("world", "parent", "answer", "p", "state")
        self.records = [dict(zip(keys, one)) | {"note": ""} for one in records]
        self.program = ["--", sys.executable, ROOT / "checker/tests/teleport.py"]

    def pack(self):
        left = self.space / "teleport"
        left.with_suffix(".worlds").write_text("".join(json.dumps(one) + "\n" for one in self.records))
        left.with_suffix(".json").write_text('{"failed": "0", "passed": "1", "unknown": "0"}')
        left.with_suffix(".checked").write_text('{"ok": true}')
        return run("pack", left, self.space / "t", "--where", "here", "--program", "teleport",
                   "--title", "Teleportation", *NOTED, *self.program)

    def test_every_future_runs_again(self):
        code, said = self.pack()
        self.assertEqual(code, 0, said)
        self.assertEqual(json.loads(said)["checks"]["repeated"]["state"], "passed")
        code, said = run("check", self.space / "t", *self.program)
        self.assertEqual((code, json.loads(said)["checks"]["repeated"]["state"]), (0, "passed"))
        self.assertEqual(json.loads(said)["level"], "application replayed")

    def test_a_program_that_behaves_otherwise_is_found(self):
        self.program.append("--forget-z")
        code, said = self.pack()
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(said)["checks"]["repeated"]["state"], "failed")
        self.assertEqual(check(self.space / "t").level, "inconsistent")

    def test_a_program_that_cannot_run_is_no_finding(self):
        self.pack()
        code, said = run("check", self.space / "t", "--", self.space / "no-such-program")
        said = json.loads(said)
        self.assertEqual((code, said["ok"], said["checks"]["repeated"]["state"]), (2, False, "not done"))

    def test_a_program_that_changes_its_mind_varies(self):
        """The real checker finds it, and the package says so to everyone who reads it."""
        (self.space / "teleport.models").write_text('{"coin": {"one_of": ["1/2", "1/2"]}}')
        self.program = ["--", sys.executable, ROOT / "evidence/tests/flaky.py", self.space / "count"]
        code, said = self.pack()
        self.assertEqual((code, json.loads(said)["checks"]["repeated"]["state"]), (1, "varies"), said)
        report = check(self.space / "t")
        self.assertEqual((report.checks["repeated"]["state"], report.sound, report.level), ("varies", True, "arithmetic"))

    def test_several_futures_at_one_time(self):
        self.pack()
        code, said = run("check", self.space / "t", "--parallel", 4, *self.program)
        self.assertEqual((code, json.loads(said)["level"]), (0, "application replayed"), said)
        self.assertNotEqual(run("check", self.space / "t", "--parallel", 0, *self.program)[0], 0)
