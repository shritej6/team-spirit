"""A missing, double or changed record is found, and each other fault too."""
import json

from evidence import package
from evidence.checks import check

from .plant import ROOT, Planted, changed


class Checks(Planted):
    def failed(self, expected=None):
        report = check(self.folder, expected)
        return [name for name, one in report.checks.items() if one["state"] == "failed"]

    def test_the_real_packages_are_sound(self):
        for self.kind, futures in (("upgrade-now", 53), ("upgrade-before", 95)):
            self.fresh()
            report = check(self.folder)
            states = {name: one["state"] for name, one in report.checks.items()}
            self.assertEqual(states.pop("repeated"), "not done")
            self.assertEqual(set(states.values()), {"passed"}, report.checks)
            self.assertEqual(len(report.worlds), futures + 1)

    def test_every_missing_double_or_changed_record_is_found(self):
        lines = self.lines()
        for at, line in enumerate(lines):
            for planted in ([], [line, line], [changed(line, note="other")], [changed(line, state="failed")]):
                with self.subTest(record=at, planted=planted):
                    self.put(lines[:at] + planted + lines[at + 1:])
                    self.assertEqual(self.failed(), ["files"])

    def test_most_are_found_even_with_a_new_manifest(self):
        lines = self.lines()
        for at in range(1, len(lines)):
            line = lines[at]
            for planted, by in (([], "totals"), ([line, line], "records"),
                                ([changed(line, state="failed")], "totals"),
                                ([changed(line, p="1/54")], "totals"),
                                ([changed(line, p="1/52")], "records")):
                with self.subTest(record=at, planted=planted):
                    self.fresh()
                    self.put(lines[:at] + planted + lines[at + 1:], hide=True)
                    self.assertIn(by, self.failed())

    def test_only_the_id_finds_a_change_that_fits_in_every_place(self):
        """The limit that INTERFACES.md names: a whole package made up anew."""
        self.kind = "upgrade-before"
        self.fresh()
        self.put([line.replace('"failed"', '"passed"') for line in self.lines()], hide=True)
        self.manifest(lambda manifest: manifest.update(totals={"failed": "0", "passed": "1", "unknown": "0"}))
        self.assertEqual(self.failed(), [])
        self.assertEqual(self.failed(self.id), ["manifest"])

    def test_a_chance_that_is_not_the_models(self):
        lines = self.lines()
        lines[1], lines[2] = changed(lines[1], p="1/106"), changed(lines[2], p="3/106")
        self.put(lines, hide=True)
        self.assertEqual(self.failed(), ["manifest", "chances"])

    def test_a_note_of_another_step(self):
        lines = self.lines()
        note = json.loads(lines[9])["note"].replace("step 8", "step 7")
        self.put(lines[:9] + [changed(lines[9], note=note)] + lines[10:], hide=True)
        self.assertEqual(self.failed(), ["manifest", "steps"])

    def test_files_missing_added_or_linked(self):
        (self.folder / "steps.json").unlink()
        self.assertEqual(self.failed(), ["files"])
        (self.folder / "steps.json").symlink_to(ROOT / "results/evidence/upgrade-now/steps.json")
        self.assertEqual(self.failed(), ["files"])
        self.fresh()
        (self.folder / "run.db").write_text("")
        self.assertEqual(self.failed(), ["files"])

    def test_a_manifest_that_is_not_in_the_format(self):
        for change in (lambda m: m.update(more=1), lambda m: m.pop("totals"), lambda m: m.update(format="evidence 2"), lambda m: m.pop("format"),
                       lambda m: m["run"].update(ended_well="yes"), lambda m: m.update(code={}),
                       lambda m: m.update(code={"shield": "HEAD"}), lambda m: m["run"].update(link="https://example.com"),
                       lambda m: m["totals"].update(failed="0.0"), lambda m: m["totals"].update(failed=0),
                       lambda m: m["files"].update({"../x": {"bytes": 0, "sha256": "0" * 64}}),
                       lambda m: m["checks"].update(records={"state": "fine", "why": ""})):
            self.fresh()
            self.manifest(change)
            self.assertEqual(self.failed(), ["manifest"])
        for text in ("", "[]", '{"format": "evidence 1", "format": "evidence 1"}', "[" * 100000):
            (self.folder / "manifest.json").write_text(text)
            self.assertEqual(self.failed(), ["manifest"])

    def test_a_check_that_was_not_done_cannot_be_claimed(self):
        self.manifest(lambda manifest: manifest["checks"].pop("private"))
        self.assertEqual(self.failed(), ["manifest"])
        self.fresh()
        (self.folder / "models.json").unlink()
        self.manifest(lambda manifest: manifest["files"].pop("models.json"))
        self.assertEqual(self.failed(), ["manifest"])
        self.assertIn("chances", check(self.folder).checks["manifest"]["why"])

    def test_the_makers_word_is_not_our_check(self):
        self.manifest(lambda manifest: manifest["checks"].update(repeated={"state": "passed", "why": "all 53"}))
        repeated = check(self.folder).checks["repeated"]
        self.assertEqual(repeated["state"], "not done")
        self.assertIn("Its maker says: all 53", repeated["why"])

    def test_a_difference_that_the_maker_saw_counts(self):
        self.manifest(lambda manifest: manifest["checks"].update(repeated={"state": "failed", "why": "root:7"}))
        report = check(self.folder)
        self.assertEqual((report.checks["repeated"]["state"], report.sound, report.level), ("failed", False, "inconsistent"))

    def test_no_folder(self):
        self.assertEqual(check(self.space / "none").checks["manifest"]["state"], "failed")
        self.assertEqual(package.parse(b"{}", "x"), {})
