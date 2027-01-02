"""The older shield is blocked and the fixed one passes. Nothing that was changed, left out or
not finished passes.
"""
import ast
import contextlib
import hashlib
import io
import json
import re
import shutil
import sqlite3
import subprocess
import sys
import unittest
from fractions import Fraction

from evidence.pack import from_app, from_package, origin, pack
from evidence.tests.plant import PACKAGES, ROOT, RUNS, Planted, changed
from release.__main__ import main
from release.answer import BLOCK, PASS, REVIEW
from release.decide import decide, read_policy

POLICY = ROOT / "release/upgrade.json"


def manifest_of(kind):
    data = (PACKAGES / kind / "manifest.json").read_bytes()
    return json.loads(data), hashlib.sha256(data).hexdigest()


class Release(Planted):
    def setUp(self):
        super().setUp()
        self.policy = read_policy(POLICY)
        self.code = manifest_of("upgrade-now")[0]["code"]

    def decided(self, **other):
        """The decision about the package. `other` replaces the policy, the id or the code."""
        given = {"policy": self.policy, "expected": self.id, "code": self.code} | other
        return decide(self.folder, given["policy"], given["expected"], given["code"])

    def review(self, because, **other):
        """Expects a REVIEW because of `because`."""
        made = self.decided(**other)
        self.assertEqual(made.decision, REVIEW, made.reasons)
        self.assertIn(because, "; ".join(made.reasons))

    def test_the_fixed_shield_passes(self):
        made = self.decided()
        self.assertEqual((made.decision, made.reasons), (PASS, ["all 53 futures passed"]))
        self.assertEqual(made.shown()["futures"], {"failed": 0, "passed": 53, "unknown": 0})

    def test_an_older_release_passes_with_its_own_package_only(self):
        self.kind = "upgrade-now-1"
        self.fresh()
        manifest, number = manifest_of(self.kind)
        self.assertEqual(number, "adc51b6b1f8fa5c2f3b0d9b0622c1858b4131329799a285a6f5c0fda81f168ff")
        self.assertEqual(self.decided(expected=number, code=manifest["code"]).decision, PASS)
        self.review("shield/agent is not the one that was tested", expected=number)

    def test_the_older_shield_is_blocked(self):
        self.kind = "upgrade-before"
        self.fresh()
        manifest, number = manifest_of(self.kind)
        made = self.decided(expected=number, code=manifest["code"])
        self.assertEqual(made.decision, BLOCK)
        self.assertIn("33 of 95", made.reasons[0])
        self.assertEqual(made.shown()["failure_rate_between"], ["33/95", "33/95"])

    def test_half_a_run_is_for_a_person(self):
        """A real ledger, set back to how it was before the later futures had run."""
        made = self.decided(expected=self.half_run())
        self.assertEqual(made.decision, REVIEW)
        said = "; ".join(made.reasons)
        for because in ("26 of 53 futures have no result", "did not end well", "49.0566% is not known", "27 futures"):
            self.assertIn(because, said)
        self.assertEqual(made.shown()["futures"], {"failed": 0, "passed": 27, "unknown": 26})

    def half_run(self, kind="upgrade-now", keep=27):
        """Packs a real run in which the futures from number `keep` on did not run. Returns its id."""
        source = self.space / "half"
        shutil.copytree(next(RUNS.glob(f"{kind}-*")), source)
        about = json.loads((source / "about.json").read_text())
        (source / "about.json").write_text(json.dumps(about | {"failed_to_run": True}))
        db = sqlite3.connect(source / "run.db")
        db.execute("UPDATE worlds SET state = 'planned', note = '' WHERE parent = 'root' AND CAST(answer AS INT) >= ?",
                   (keep,))
        db.commit()
        db.close()
        shutil.rmtree(self.folder)
        return pack(from_app(source), self.folder, {"where": "here", "program": "upgrade"}, self.code,
                    origin("live", "HEAD"), ["half a run"])[0]

    def test_half_a_run_that_failed_already_is_blocked(self):
        number = self.half_run("upgrade-before", keep=40)
        self.assertEqual(self.decided(expected=number).decision, BLOCK)

    def test_no_missing_or_changed_result_ever_passes(self):
        lines = self.lines()
        for at, line in enumerate(lines):
            other = {"passed": "failed"}.get(json.loads(line)["state"], "passed")
            for planted in ([], [line, line], [changed(line, state=other)], [changed(line, state="unstable")]):
                for hide in (False, True):
                    with self.subTest(record=at, planted=planted, hide=hide):
                        self.fresh()
                        self.put(lines[:at] + planted + lines[at + 1:], hide)
                        self.assertEqual(self.decided().decision, REVIEW)
                        self.assertNotEqual(self.decided(expected=None).decision, PASS)

    def test_failures_rewritten_as_passed_do_not_pass(self):
        """The whole package of the older shield, made up to look like a good one."""
        self.kind = "upgrade-before"
        self.fresh()
        self.put([line.replace('"failed"', '"passed"') for line in self.lines()], hide=True)
        self.manifest(lambda m: m.update(totals={"failed": "0", "passed": "1", "unknown": "0"}, code=self.code))
        self.review("its note says otherwise", expected=None)
        steps = ["not killed"] + [f"killed before step {n}, {step}" for n, step in
                                  enumerate(json.loads((self.folder / "steps.json").read_text()), 1)]
        first, *others = self.lines()
        self.put([first] + [changed(line, note=f"{step}: nobody cut off") for line, step in zip(others, steps, strict=True)],
                 hide=True)
        self.review("no id was given", expected=None)
        self.review("not the package", expected=manifest_of(self.kind)[1])

    def test_other_code_or_none(self):
        self.review("shield/agent is not the one", code=self.code | {"shield/agent": "0" * 40})
        self.manifest(lambda manifest: manifest.update(code=None))
        self.review("did not note which code", expected=None)

    def test_a_run_of_something_else(self):
        self.manifest(lambda manifest: manifest["run"].update(program="vote"))
        self.review("'vote'", expected=None)

    def test_what_the_policy_asks_for(self):
        make = type(self.policy)
        base = vars(self.policy)
        self.review("repeated is needed", policy=make(**base | {"checks": ("repeated",)}))
        self.review("60 are needed", policy=make(**base | {"least_futures": 60}))
        self.kind = "upgrade-before"
        self.fresh()
        manifest, number = manifest_of(self.kind)
        made = self.decided(policy=make(**base | {"most_failed": Fraction(1, 2)}), expected=number, code=manifest["code"])
        self.assertEqual((made.decision, made.reasons), (PASS, ["33 futures failed, which the policy allows"]))

    def test_unknowns_count_as_failures_for_a_pass(self):
        half = self.half_run()
        loose = vars(self.policy) | {"checks": (), "least_futures": 1, "most_failed": Fraction(26, 53) - Fraction(1, 10**9)}
        self.review("not known", expected=half, policy=type(self.policy)(**loose))


    def test_it_says_what_it_is_based_on(self):
        shown = self.decided().shown()
        self.assertEqual(shown["policy"], hashlib.sha256(POLICY.read_bytes()).hexdigest())
        self.assertEqual((shown["level"], shown["level_said"]), ("arithmetic", "application replayed"))
        self.assertEqual((shown["checks_failed"], shown["checks_missing"]), ([], ["repeated"]))
        self.assertEqual(set(shown["checks_passed"]) | {"repeated"}, set(shown["checks"]))
        self.assertIn("does not mean that the software is safe in production", shown["means"])
        self.put(self.lines()[:-1])
        shown = self.decided().shown()
        self.assertEqual((shown["decision"], shown["level"], shown["checks_failed"]), (REVIEW, "inconsistent", ["files"]))

    def anew(self, kind="live", **checks):
        """The good package in format 2, and its id."""
        old = self.folder.rename(self.space / f"old-{kind}-{len(checks)}")
        pack(from_package(old), self.folder, {}, self.code, origin(kind) | {"commit": "0" * 40}, ["one server"])
        self.manifest(lambda manifest: manifest["checks"].update(checks))
        return hashlib.sha256((self.folder / "manifest.json").read_bytes()).hexdigest()

    def test_format_2_passes_only_when_it_ran_live(self):
        self.assertEqual(self.decided(expected=self.anew()).decision, PASS)
        for kind in ("recorded", "simulated"):
            self.fresh()
            self.review(f"the futures are {kind}", expected=self.anew(kind))

    def test_a_future_that_varies_is_for_a_person(self):
        number = self.anew(repeated={"state": "varies", "why": "root:7 ends otherwise"})
        self.review("root:7", expected=number)
        self.assertEqual(self.decided(expected=number).shown()["checks_failed"], ["repeated"])


class Code(unittest.TestCase):
    """The policy names what the upgrade runs, all of it, and the guide says the same."""

    def needed(self, name, known=()):
        """A program of the shield, and every file of the shield that it imports."""
        found = {name, *known}
        tree = ast.parse((ROOT / "shield" / name).read_text())
        for node in ast.walk(tree):
            names = [one.name for one in node.names] if isinstance(node, ast.Import) else \
                [node.module] if isinstance(node, ast.ImportFrom) and node.module else []
            for other in {f"{one.split('.')[0]}.py" for one in names} - found:
                if (ROOT / "shield" / other).is_file():
                    found |= self.needed(other, found)
        return found

    def test_the_policy_names_all_that_the_upgrade_imports(self):
        code = set(json.loads(POLICY.read_text())["code"])
        self.assertEqual({f"shield/{name}" for name in self.needed("shield.py")} | {"shield/agent", "scripts/build-shield.sh"}, code)

    def test_the_guide_names_each_of_them(self):
        said = next(line for line in (ROOT / "release/README.md").read_text().splitlines() if line.startswith("- The policy names"))
        self.assertEqual(set(re.findall(r"`((?:shield|scripts)/[^`]+)`", said)), set(json.loads(POLICY.read_text())["code"]))


class Command(Planted):
    """The command line, whose exit code stops a release."""

    def run_it(self, *words):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main([str(word) for word in words])
        return code, json.loads(out.getvalue()), err.getvalue()

    def test_an_error_is_never_a_pass(self):
        bad = self.space / "policy.json"
        good = json.loads(POLICY.read_text())
        for policy in ("", "[]", json.dumps(good | {"most_failed": 0}), json.dumps(good | {"code": []}),
                       json.dumps(good | {"checks": ["all"]}), json.dumps(good | {"least_futures": 0}),
                       json.dumps(good | {"more": 1})):
            bad.write_text(policy)
            code, made, _ = self.run_it(self.folder, "--policy", bad, "--code", "HEAD", "--id", self.id)
            self.assertEqual((code, made["decision"]), (2, REVIEW), policy)
        for folder, commit in ((self.folder, "no-such-commit"), (self.space / "none", "HEAD")):
            code, made, _ = self.run_it(folder, "--policy", POLICY, "--code", commit, "--id", self.id)
            self.assertEqual((code, made["decision"]), (2, REVIEW))

    def test_the_commit_is_named_in_full(self):
        head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
        for folder in (self.folder, self.space / "none"):
            _, made, _ = self.run_it(folder, "--policy", POLICY, "--code", "HEAD", "--id", self.id)
            self.assertEqual((made["commit"], made["policy"]), (head, hashlib.sha256(POLICY.read_bytes()).hexdigest()))

    def test_a_missing_checker_is_a_review(self):
        """Without it nothing can be imported, and Python's own exit code would mean BLOCK."""
        for folder in ("release", "evidence", "results/evidence"):
            shutil.copytree(ROOT / folder, self.space / "copy" / folder)
        done = subprocess.run([sys.executable, "-m", "release", "results/evidence/upgrade-now", "--policy",
                               "release/upgrade.json", "--code", "HEAD", "--id", self.id],
                              cwd=self.space / "copy", capture_output=True, text=True)
        self.assertEqual(done.returncode, 2, done.stderr)
        self.assertEqual(json.loads(done.stdout)["decision"], REVIEW)
        self.assertIn("checker", done.stderr)

    def test_the_words_say_why(self):
        code, made, said = self.run_it(self.folder, "--policy", POLICY, "--code", "HEAD")
        self.assertEqual((code, made["decision"]), (2, REVIEW))
        self.assertTrue(said.startswith("REVIEW: "), said)


if __name__ == "__main__":
    unittest.main()
