"""Somebody tries to get a PASS that the evidence does not give.

Every attack works on a copy, in both formats, through the command line that CI uses.
An attack is tried twice: with the id of the real package, as in our CI, and with the
id of the forged one, as if the forger could choose that too.
"""
import contextlib
import hashlib
import io
import json
import shutil
import sys
import unittest
from unittest import mock

from evidence.pack import from_package, origin, pack
from evidence.tests.plant import PACKAGES, ROOT, Planted, changed
from release.__main__ import main

POLICY = ROOT / "release/upgrade.json"
PLAYER = (sys.executable, "-S", "-E", ROOT / "release/tests/player.py")


def prints():
    """The SHA-256 of every file of the published packages."""
    return {path: hashlib.sha256(path.read_bytes()).hexdigest() for path in PACKAGES.glob("*/*") if path.is_file()}


class Cheat(Planted):
    """The attacks on a package of format 1."""

    form = "evidence 1"

    @classmethod
    def setUpClass(cls):
        cls.before = prints()

    @classmethod
    def tearDownClass(cls):
        if prints() != cls.before:
            raise AssertionError("an attack changed a published package")

    def fresh(self):
        super().fresh()
        if self.form == "evidence 2":
            good = self.space / f"{self.kind}-2"
            if not good.exists():
                old = self.folder.rename(self.space / f"{self.kind}-1")
                code = json.loads((old / "manifest.json").read_text())["code"]
                # Any commit will do: the decision compares the ids of the files.
                pack(from_package(old), good, {}, code, origin("live") | {"commit": "0" * 40}, ["one server"])
            shutil.rmtree(self.folder, ignore_errors=True)
            shutil.copytree(good, self.folder)

    def own_id(self):
        """The id of the package as it is now, after the forgery."""
        path = self.folder / "manifest.json"
        return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else "0" * 64

    def answer(self, number, *more):
        """Decides about the package with this id. The exit code must fit the decision."""
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            code = main([str(word) for word in (self.folder, "--policy", POLICY, "--code", "HEAD", "--id", number, *more)])
        made = json.loads(out.getvalue())
        self.assertEqual(code, {"PASS": 0, "BLOCK": 1, "REVIEW": 2}[made["decision"]])
        return made

    def no_pass(self, what, because=""):
        """Expects a REVIEW with both ids, because of `because`."""
        for number in (self.id, self.own_id()):
            with self.subTest(what, real_id=number == self.id):
                made = self.answer(number)
                self.assertEqual(made["decision"], "REVIEW", made["reasons"])
        # With the forger's own id, the reason must be the forgery itself.
        self.assertIn(because, "; ".join(made["reasons"]))

    def test_without_an_attack_it_passes(self):
        """Without this, the tests below would show nothing."""
        self.assertEqual(self.answer(self.id)["decision"], "PASS")

    def test_records_that_are_missing_double_or_contradict(self):
        lines = self.lines()
        last, other = lines[-1], changed(lines[-1], state="failed")
        for what, forged, because in (
                ("missing", lines[:-1], "totals"), ("double", [*lines, last], "appears twice"),
                ("contradicting, last", [*lines, other], "appears twice"),
                ("contradicting, first", [other, *lines], "appears twice"),
                ("a second name for one future", [*lines, last.replace('52"', '052"')], "add up"),
                ("a number that is not there", [*lines[:-1], last.replace('52"', '53"')], "chances"),
                ("nothing", [], "records")):
            self.fresh()
            self.put(forged, hide=True)
            self.no_pass(what, because)

    def test_a_missing_record_whose_total_was_changed_too(self):
        self.put(self.lines()[:-1], hide=True)
        self.manifest(lambda m: m["totals"].update(passed="52/53", unknown="1/53"))
        self.manifest(lambda m: m["checks"]["steps"].update(state="not done"))
        self.no_pass("missing, and honest about it", "is not known")

    def test_a_changed_total(self):
        for totals in ({"failed": "1/53", "passed": "52/53"}, {"unknown": "1/53"}, {"passed": "52/53"}, {"passed": "1.0"}):
            self.fresh()
            self.manifest(lambda m: m["totals"].update(totals))
            self.no_pass(totals)

    def test_a_missing_or_strange_manifest(self):
        path = self.folder / "manifest.json"
        for what, text in (("empty", ""), ("a list", "[]"), ("deep", "[" * 100_000), ("not text", "\udcff")):
            path.write_text(text, errors="surrogateescape")
            self.no_pass(what, "manifest")
        path.unlink()
        self.no_pass("none", "manifest.json is missing")

    def test_an_unknown_format(self):
        for form in ("evidence 3", "evidence 10", "Evidence 1", "", None, 2, ["evidence 1"]):
            self.fresh()
            self.manifest(lambda m: m.update(format=form))
            self.no_pass(form, "format")
        self.manifest(lambda m: m.update(format="evidence 3"))
        self.assertEqual(self.answer(self.own_id())["level"], "not supported")

    def test_every_file_cut_off(self):
        for name in sorted(path.name for path in self.folder.iterdir()):
            whole = (self.folder / name).stat().st_size
            for length in (0, 1, whole // 2, whole - 2):
                self.fresh()
                data = (self.folder / name).read_bytes()[:length]
                (self.folder / name).write_bytes(data)
                self.no_pass(f"{name}, {length} bytes")
                if name != "manifest.json":
                    self.manifest(lambda m: m["files"].update({name: {
                        "bytes": length, "sha256": hashlib.sha256(data).hexdigest()}}))
                    self.no_pass(f"{name}, {length} bytes, and a manifest that fits")

    def test_the_id_of_another_run(self):
        for number in (self.before[PACKAGES / "upgrade-before/manifest.json"], "0" * 64, self.id[:-1], self.id.upper()):
            self.assertEqual(self.answer(number)["decision"], "REVIEW")

    def test_other_source(self):
        good = json.loads((self.folder / "manifest.json").read_text())["code"]
        for path in good:
            for code in (good | {path: "0" * 40}, {name: one for name, one in good.items() if name != path}):
                self.fresh()
                self.manifest(lambda m: m.update(code=code))
                self.no_pass(path, f"{path} is not the one that was tested")

    def test_the_older_shields_run_under_the_new_ones_name(self):
        code = json.loads((self.folder / "manifest.json").read_text())["code"]
        self.kind = "upgrade-before"
        self.fresh()
        self.manifest(lambda m: m.update(code=code))
        self.assertEqual(self.answer(self.id)["decision"], "REVIEW")
        self.assertEqual(self.answer(self.own_id())["decision"], "BLOCK")


class CheatFormat2(Cheat):
    """The same attacks on a package of format 2, and those that only it can have."""

    form = "evidence 2"

    def test_a_level_that_nobody_reached(self):
        for level in ("application replayed", "machine reproduced", "structure"):
            self.fresh()
            self.manifest(lambda m: m.update(level=level))
            self.no_pass(level, "level")

    def test_a_format_1_package_in_disguise(self):
        self.manifest(lambda m: m.update(format="evidence 1"))
        self.no_pass("format 2 that says it is 1", "fields")


class Replay(Planted):
    """The futures are run again, and something is wrong with that."""

    answer = Cheat.answer

    def test_a_good_replay_passes(self):
        made = self.answer(self.id, "--", *PLAYER)
        self.assertEqual((made["decision"], made["level"]), ("PASS", "application replayed"), made["reasons"])

    def test_no_bad_replay_passes(self):
        for what, program in (
                ("another result", (*PLAYER, 7)), ("no such program", (self.space / "none",)),
                ("it crashes", ("false",)), ("it ends without a word", ("true",)), ("nonsense", ("echo", "fine")),
                ("a verdict without a question", ("echo", '{"cmd": "VERDICT", "result": "pass", "note": ""}'))):
            with self.subTest(what):
                made = self.answer(self.id, "--", *program)
                self.assertEqual(made["decision"], "REVIEW")
                self.assertNotIn("repeated", made["checks_passed"])
                self.assertNotEqual(made["level"], "application replayed")

    def test_a_checker_that_crashes_or_says_nothing(self):
        for what, python in (("crash", "false"), ("no answer", "true"), ("missing", str(self.space / "none"))):
            with self.subTest(what), mock.patch("evidence.checks.sys.executable", python):
                self.assertEqual(self.answer(self.id, "--", *PLAYER)["decision"], "REVIEW")


if __name__ == "__main__":
    unittest.main()
