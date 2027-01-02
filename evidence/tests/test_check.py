"""A missing, double or changed record is found, and so is each other planted fault."""
import json

from evidence import package
from evidence.checks import _all_well, check

from .plant import ROOT, Planted, changed


class Checks(Planted):
    def failed(self, expected=None):
        """The names of the checks that failed."""
        report = check(self.folder, expected)
        return [name for name, one in report.checks.items() if one["state"] == "failed"]

    def test_the_real_packages_are_sound(self):
        for self.kind, futures in (("upgrade-now", 53), ("upgrade-now-1", 53), ("upgrade-before", 95)):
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
        """The limit that INTERFACES.md names: a whole package made up anew, its notes too."""
        self.kind = "upgrade-before"
        self.fresh()
        self.put([line.replace('"failed"', '"passed"') for line in self.lines()], hide=True)
        self.manifest(lambda manifest: manifest.update(totals={"failed": "0", "passed": "1", "unknown": "0"}))
        self.assertEqual(self.failed(), ["manifest", "steps"])
        self.put([self.noted(line, "nobody cut off") for line in self.lines()], hide=True)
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

    def noted(self, line, said):
        """The record with another end of its note. The first record has no note."""
        note = json.loads(line)["note"]
        return changed(line, note=f"{note.split(': ')[0]}: {said}") if note else line

    def test_a_note_that_says_the_opposite_of_the_verdict(self):
        all_well = "old connections: 20 requests answered before the upgrade, {} of 20 after; new customers: {} of 8 served"
        for said in ("4 of 20 old connections cut off", "nobody cut off; 1 of 20 old connections cut off",
                     "nobody cut off, but the page was wrong", "", "nginx's main process is dead, and its workers still serve pages",
                     f"nobody cut off ({all_well.format(19, 8)})", f"nobody cut off ({all_well.format(20, 0)})",
                     f"4 of 20 old connections cut off ({all_well.format(16, 8)})"):
            with self.subTest(said):
                self.fresh()
                lines = self.lines()
                self.put(lines[:9] + [self.noted(lines[9], said)] + lines[10:], hide=True)
                self.assertEqual(self.failed(), ["manifest", "steps"])
                self.assertIn("root:8", check(self.folder).checks["steps"]["why"])
        self.fresh()
        self.put(lines[:9] + [self.noted(lines[9], f"nobody cut off ({all_well.format(20, 8)})")] + lines[10:], hide=True)
        self.assertEqual(self.failed(), [])

    def test_every_recorded_note_of_the_upgrade_fits_its_result(self):
        """Also the longer notes of today, which the packages do not have yet."""
        runs = [*(ROOT / "results").glob("upgrade-killed*.jsonl"), *(ROOT / "results").glob("upgrade-repeated-*.jsonl")]
        ended = [one for run in runs for one in map(json.loads, run.read_text().splitlines())
                 if one.get("state") in ("passed", "failed")]
        self.assertTrue(any(" (old connections: " in one["note"] for one in ended))
        for one in ended:
            self.assertEqual(_all_well(one["note"].split(": ", 1)[1]), one["state"] == "passed", one)

    def test_a_failure_whose_note_says_that_all_was_well(self):
        self.kind = "upgrade-before"
        self.fresh()
        lines = self.lines()
        at = next(at for at, line in enumerate(lines) if json.loads(line)["state"] == "failed")
        self.put(lines[:at] + [self.noted(lines[at], "nobody cut off")] + lines[at + 1:], hide=True)
        self.assertEqual(self.failed(), ["manifest", "steps"])

    def test_what_a_mac_leaves_in_a_folder_is_no_part_of_the_package(self):
        path = self.folder / ".DS_Store"
        path.write_bytes(b"\0\0\0\1Bud1")
        report = check(self.folder, self.id)
        self.assertTrue(report.sound, report.checks)
        self.assertIn(".DS_Store was left out", report.checks["files"]["why"])
        self.assertNotIn(".DS_Store", json.dumps(report.manifest))
        lines = self.lines()
        self.put(lines[:-1])
        self.assertEqual(self.failed(), ["files"])
        self.fresh()
        for name in (".ds_store", ".DS_Store.txt", "._records.jsonl", ".hidden", "DS_Store"):
            (self.folder / name).write_text("")
            self.assertEqual(self.failed(), ["files"], name)
            (self.folder / name).unlink()
        path.symlink_to("records.jsonl")
        self.assertEqual(self.failed(), ["files"])
        path.unlink()
        path.mkdir()
        self.assertEqual(self.failed(), ["files"])

    def test_files_missing_added_or_linked(self):
        (self.folder / "steps.json").unlink()
        self.assertEqual(self.failed(), ["files"])
        (self.folder / "steps.json").symlink_to(ROOT / "results/evidence/upgrade-now/steps.json")
        self.assertEqual(self.failed(), ["files"])
        self.fresh()
        (self.folder / "run.db").write_text("")
        self.assertEqual(self.failed(), ["files"])

    def test_a_manifest_that_is_not_in_the_format(self):
        self.kind = "upgrade-now-1"         # test_origin.py does the same with format 2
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
