"""Format 2: a package says where it comes from, and how far it was checked."""
import json
import subprocess
import unittest

from evidence import level
from evidence.checks import Report, _repeat_found, check, one
from evidence.pack import Left, code_ids, from_package, pack

from .plant import ROOT, Planted
from .test_pack import NOTED, run

OLD_IDS = {"upgrade-now-1": "adc51b6b1f8fa5c2f3b0d9b0622c1858b4131329799a285a6f5c0fda81f168ff",
           "upgrade-before": "f6e16c34278d06f54d1ceeef96b872c68ec27431d4f7da95dc6563f9d0a97489"}


class Second(Planted):
    """`self.folder` is the fixed shield's package, packed anew in format 2, without its code."""

    kind = "upgrade-now-1"                  # of format 1

    def fresh(self):
        super().fresh()
        self.manifest(lambda manifest: manifest.update(code=None))
        old = self.folder.rename(self.space / f"old-{len(list(self.space.iterdir()))}")
        code, said = run("pack", old, self.folder, *NOTED, "--virtax", "0.1.29", "--cpus", 4, "--nested", "yes")
        self.assertEqual(code, 0, said)

    def states(self):
        return {name: one["state"] for name, one in check(self.folder).checks.items()}

    def test_it_is_sound_and_says_what_was_noted(self):
        report = check(self.folder, self.id)
        self.assertTrue(report.sound, report.checks)
        self.assertEqual((report.level, report.level_said), ("arithmetic", "arithmetic"))
        self.assertEqual(report.manifest["origin"], {
            "kind": "live", "commit": None, "engine": None, "virtax": "0.1.29", "at_once": None,
            "hardware": {"cpus": 4, "memory_gib": None, "nested": True}})
        self.assertEqual(report.manifest["limits"], ["one server"])

    def test_an_origin_that_is_not_in_the_format(self):
        for change in (lambda m: m.pop("origin"), lambda m: m.pop("limits"), lambda m: m.update(limits=[]),
                       lambda m: m.update(limits=[" "]), lambda m: m.update(format="evidence 1"),
                       lambda m: m["origin"].update(kind="real"), lambda m: m["origin"].update(kind=["live"]),
                       lambda m: m["origin"].pop("virtax"), lambda m: m["origin"].update(machine="x"),
                       lambda m: m["origin"].update(commit="HEAD"), lambda m: m["origin"].update(virtax=1),
                       lambda m: m["origin"].update(at_once=0), lambda m: m["origin"].update(at_once=True),
                       lambda m: m["origin"]["hardware"].update(nested="no"),
                       lambda m: m["origin"]["hardware"].update(cpus=True), lambda m: m["origin"].update(hardware=None),
                       lambda m: m.update(code={"shield": "0" * 40}), lambda m: m.update(level="perfect"),
                       lambda m: m.update(level=None)):
            self.fresh()
            self.manifest(change)
            report = check(self.folder)
            self.assertEqual((report.checks["manifest"]["state"], report.level), ("failed", "inconsistent"))

    def test_no_other_level_can_be_claimed(self):
        for wrong in ("structure", "application replayed", "machine reproduced", "inconsistent"):
            self.fresh()
            self.manifest(lambda manifest: manifest.update(level=wrong))
            self.assertEqual(self.states()["manifest"], "failed", wrong)

    def test_a_repeat_that_only_its_maker_did_is_not_our_level(self):
        self.manifest(lambda manifest: manifest.update(level="application replayed"))
        self.manifest(lambda manifest: manifest["checks"].update(repeated={"state": "passed", "why": "all 53"}))
        report = check(self.folder)
        self.assertEqual((report.sound, report.level, report.level_said), (True, "arithmetic", "application replayed"))

    def test_a_future_that_varies_for_its_maker_varies(self):
        self.manifest(lambda manifest: manifest["checks"].update(repeated={"state": "varies", "why": "root:7"}))
        self.assertEqual(self.states()["repeated"], "varies")
        self.assertEqual(run("check", self.folder)[0], 1)
        self.manifest(lambda manifest: manifest["checks"].update(totals={"state": "varies", "why": ""}))
        self.assertEqual(self.states()["manifest"], "failed")

    def test_a_secret_in_a_limit(self):
        self.manifest(lambda manifest: manifest.update(limits=["only on server 203.0.113.7"]))
        self.assertEqual(self.states()["private"], "failed")

    def test_a_repeat_that_cannot_be_done_is_no_success(self):
        code, said = run("check", self.folder, "--", self.space / "no-such-program")
        self.assertNotEqual(code, 0)
        self.assertFalse(json.loads(said)["ok"])


class Old(Planted):
    def test_packages_of_format_1_keep_their_ids(self):
        for self.kind, number in OLD_IDS.items():
            self.fresh()
            report = check(self.folder, number)
            self.assertTrue(report.sound, report.checks)
            self.assertEqual((report.level, report.level_said), ("arithmetic", None))

    def test_who_does_not_say_where_it_ran_gets_format_1(self):
        """To the last letter as before, so that what was decided from such a package stays the same."""
        for self.kind, number in OLD_IDS.items():
            self.fresh()
            old = json.loads((self.folder / "manifest.json").read_text())
            about = {name: old["run"][name] for name in ("program", "title", "where", "link")}
            left = Left(from_package(self.folder).files, old["totals"], True)
            self.assertEqual(pack(left, self.space / self.kind, about, old["code"])[0], number)
            with self.assertRaises(ValueError):
                pack(left, self.space / "x", about, old["code"], limits=["an origin is missing"])

    def test_packing_one_anew_leaves_it_as_it_was(self):
        here = code_ids("HEAD", ["shield/agent"])       # so that a later change of the shield does not matter
        self.manifest(lambda manifest: manifest.update(code=here))
        before = {path.name: path.read_bytes() for path in self.folder.iterdir()}
        commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
        code, said = run("pack", self.folder, self.space / "new", *NOTED, "--commit", "HEAD")
        self.assertEqual(code, 0, said)
        made = json.loads((self.space / "new/manifest.json").read_text())
        self.assertEqual(made["origin"]["commit"], commit)
        self.assertEqual(made["code"], here)
        self.assertEqual({path.name: path.read_bytes() for path in self.folder.iterdir()}, before)

    def test_it_is_not_packed_anew_for_other_code_or_when_damaged(self):
        self.manifest(lambda manifest: manifest["code"].update({"shield/agent": "0" * 40}))
        code, said = run("pack", self.folder, self.space / "new", *NOTED, "--commit", "HEAD")
        self.assertEqual((code, "not the commit" in said), (2, True), said)
        self.put(self.lines()[:-1])
        self.assertEqual(run("pack", self.folder, self.space / "new", *NOTED, "--commit", "HEAD")[0], 2)
        self.assertFalse((self.space / "new").exists())

    def test_an_unknown_format_is_not_supported(self):
        self.manifest(lambda manifest: manifest.update(format="evidence 3"))
        report = check(self.folder)
        self.assertEqual((report.sound, report.level), (False, "not supported"))


class Levels(unittest.TestCase):
    def checks(self, **other):
        states = dict.fromkeys(("manifest", "files", "records", "totals", "chances", "steps", "private"), "passed")
        return {name: {"state": state, "why": ""} for name, state in (states | {"repeated": "not done"} | other).items()}

    def test_each_level_needs_its_own_checks(self):
        for other, wanted in (({}, "arithmetic"), ({"chances": "not done"}, "arithmetic"), ({"totals": "not done"}, "structure"),
                              ({"repeated": "passed", "chances": "not done"}, "application replayed"),
                              ({"repeated": "varies"}, "arithmetic"), ({"repeated": "failed"}, "inconsistent")):
            self.assertEqual(level.reached(self.checks(**other)), wanted, other)
        self.assertEqual(level.reached({}), "inconsistent")
        self.assertNotEqual(Report(self.checks(files="not done")).level, "structure")

    def test_what_the_checker_answers(self):
        def problem(*kinds):
            return json.dumps({"ok": False, "varies": ["root:7"], "problems": [{"kind": kind} for kind in kinds]})
        for code, out, err, wanted in (
                (0, '{"repeated": 2}', "", "passed"), (0, '{"repeated": 1}', "", "failed"),
                (0, '{"repeated": true}', "", "not done"), (0, "", "", "not done"), (0, "[]", "", "not done"),
                (1, "", "PROBLEM: root:7", "failed"), (1, "", "No module named checker", "not done"),
                (1, problem("varies"), "PROBLEM: x", "varies"), (1, problem("varies", "time"), "PROBLEM: x", "varies"),
                (1, problem("varies", "differs"), "PROBLEM: x", "failed"), (2, problem("time"), "PROBLEM: x", "not done"),
                (-9, "", "", "not done")):
            done = subprocess.CompletedProcess([], code, out, err)
            self.assertEqual(one(lambda: _repeat_found(done, 2))["state"], wanted, (code, out, err))
        none = subprocess.CompletedProcess([], 0, '{"repeated": 0}', "")
        self.assertEqual(one(lambda: _repeat_found(none, 0))["state"], "not done")


if __name__ == "__main__":
    unittest.main()
