"""The parts of demo/packages one by one: each rule of judge.py, the choice of steps, the
commands of the owner, files of neither version, and the names of steps.
Run: python3 -m unittest discover -s demo/packages/tests"""
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import disk_steps  # noqa: E402
import judge  # noqa: E402
import owner  # noqa: E402
import points  # noqa: E402

OLD, NEW = {"libc6": "1 ii"}, {"libc6": "2 ii"}
CLEAN = {"audit": {"code": 0, "said": ""}, "damaged": [], "broken": [], "files": {}, "versions": NEW}
START = {"runs": True, "new": {"good": 8}, "code": 0, "said": ""}
KILL = {"boot": "a", "boot_now": "a", "ended": "killed", "start": START,
        "customers": {"old": {"good": 9}, "runs": True, "new": {"good": 8}, "download": []},
        "found": {**CLEAN, "versions": OLD}, "repaired": {**CLEAN, "start": START, "commands": [{}]},
        "again": {**CLEAN, "start": START, "command": {"code": 0, "said": ""}}}
POWER = {**{name: KILL[name] for name in ("start", "found", "repaired", "again")}, "boot": "b", "memory_notes": []}
DOWN = {"runs": False, "new": {}, "said": "no such symbol"}


def put(facts, path, value):
    """The facts with one value changed. `path` is its place, such as "found.versions"."""
    facts = json.loads(json.dumps(facts))  # no part is shared
    *way, last = path.split(".")
    inner = facts
    for name in way:
        inner = inner[name]
    inner[last] = value
    return facts


class Judge(unittest.TestCase):
    def says(self, fate, facts, how="apt"):
        """What judge.py finds wrong. "a" is the boot id from before the save."""
        return judge.wrong(fate, how, facts, "a", NEW)

    def test_nothing_is_lost(self):
        self.assertEqual(self.says("kill", KILL), [])
        self.assertEqual(self.says("power", POWER), [])
        self.assertEqual(self.says("end", put(put(KILL, "ended", 0), "found.versions", NEW)), [])

    def test_each_loss_is_found(self):
        for path, value, word in (("customers.old", {"good": 8, "cut off": 1}, "from before: 1 times cut off"),
                                  ("customers.old", {}, "no customer"),
                                  ("customers.new", {"wrong page": 8}, "wrong page"),
                                  ("customers.runs", False, "while the server runs on"),
                                  ("customers.download", ["a download was cut off"], "download"),
                                  ("start", DOWN, "does not start before the repair: no such symbol"),
                                  ("start.new", {"cut off": 8}, "cut off"), ("start.new", {}, "no answer"),
                                  ("repaired.start", DOWN, "does not start after the repair"),
                                  ("again.audit.said", "half installed", "after the second update: half installed"),
                                  ("again.audit.code", 2, "after the second update"),
                                  ("again.damaged", ["??5?????? /usr/sbin/nginx"], "damaged files after the second update"),
                                  ("again.broken", ["empty /usr/sbin/nginx"], "of neither version after the second update: empty"),
                                  ("again.command.code", 100, "cannot be run again"),
                                  ("again.versions", OLD, "not every package is new"),
                                  ("again.start", DOWN, "after the second update")):
            with self.subTest(path):
                found = self.says("kill", put(KILL, path, value))
                self.assertEqual(len(found), 1, found)
                self.assertIn(word, found[0])

    def test_what_the_manual_of_dpkg_allows_is_a_note_and_no_loss(self):
        facts = put(KILL, "found.audit.said", "libc6 is half installed")
        self.assertEqual(self.says("kill", facts), [])
        self.assertIn("dpkg reports an unfinished package", judge.notes(facts, OLD, NEW))

    def test_a_repair_that_only_the_second_update_ends_is_a_note(self):
        for path, value in (("repaired.audit.said", "half installed"), ("repaired.audit.code", 2), ("repaired.broken", ["empty /x"])):
            facts = put(KILL, path, value)
            self.assertEqual(self.says("kill", facts), [])
            self.assertIn("the two repair commands were not enough", judge.notes(facts, OLD, NEW))

    def test_a_reinstall_by_name_is_told_and_changes_no_verdict(self):
        stuck = put(KILL, "again.command.code", 100)
        for versions, word in ((NEW, "a reinstall by name completed the update"), (OLD, "even a reinstall by name did not help")):
            facts = {**stuck, "reinstalled": {**CLEAN, "versions": versions, "start": START}}
            self.assertEqual(self.says("kill", facts), self.says("kill", stuck))
            self.assertIn(word, judge.notes(facts, OLD, NEW))

    def test_an_update_that_ended_may_need_no_repair(self):
        facts = put(put(KILL, "ended", 0), "found.versions", NEW)
        self.assertEqual(len(self.says("end", put(facts, "found.audit.said", "half installed"))), 1)
        self.assertEqual(len(self.says("end", put(facts, "found.versions", OLD))), 1)
        self.assertEqual(len(self.says("end", put(facts, "ended", 1))), 1)
        self.assertEqual(self.says("end", put(facts, "found.versions", OLD), "config"), [])

    def test_no_verdict_when_the_machine_is_not_the_planned_one(self):
        for fate, facts in (("power", put(POWER, "boot", "a")), ("power", put(POWER, "memory_notes", ["held"])),
                            ("kill", put(KILL, "boot_now", "b")), ("kill", put(KILL, "ended", 0))):
            with self.subTest(fate), self.assertRaises(ValueError):
                self.says(fate, facts)

    def test_a_server_that_looks_healthy_and_will_not_start(self):
        self.assertTrue(judge.healthy_but_not("kill", put(KILL, "start", DOWN)))
        self.assertFalse(judge.healthy_but_not("kill", KILL))
        self.assertFalse(judge.healthy_but_not("kill", put(put(KILL, "start", DOWN), "customers.runs", False)))

    def test_connecting_again_is_no_loss(self):
        self.assertEqual(self.says("kill", put(KILL, "customers.old", {judge.AGAIN: 9})), [])

    def test_everything_that_the_owner_meets_is_noted(self):
        self.assertEqual(judge.notes(KILL, OLD, NEW), ["all old"])
        for path, value, note in (("found.damaged", ["a file"], "files are not as their package says"),
                                  ("found.broken", ["a file"], "files of neither version"),
                                  ("repaired.commands", ["one", "two"], "dpkg --configure -a was not enough")):
            self.assertEqual(judge.notes(put(KILL, path, value), OLD, NEW), [note, "all old"])
        self.assertNotIn("dpkg --configure -a was not enough", judge.notes(put(KILL, "repaired.commands", ["one"]), OLD, NEW))

    def test_notes_name_where_the_versions_are(self):
        for versions, word in ((OLD, "all old"), (NEW, "all new"), ({"libc6": "2 iU"}, "between old and new")):
            self.assertIn(word, judge.notes(put(KILL, "found.versions", versions), OLD, NEW))


class Points(unittest.TestCase):
    def test_every_step_on_what_nginx_needs_and_others_at_equal_distances(self):
        names = ["open /var/lib/dpkg/x", *["write /usr/lib/gconv/A.so.dpkg-new"] * 50,
                 "rename /usr/lib/x86_64-linux-gnu/libc.so.6.dpkg-new", "rename /etc/ld.so.cache~", "sync /var/lib/dpkg/status-new"]
        found = points.chosen(names, 5)
        self.assertEqual(found, [["open /var/lib/dpkg/x", 1], ["write /usr/lib/gconv/A.so.dpkg-new", 26],
                                 ["rename /usr/lib/x86_64-linux-gnu/libc.so.6.dpkg-new", 1], ["rename /etc/ld.so.cache~", 1],
                                 ["sync /var/lib/dpkg/status-new", 1]])
        self.assertEqual(points.chosen(names, 99), points.numbered(names))

    def test_other_libraries_with_a_like_name_are_not_needed(self):
        self.assertIsNone(points.NEEDED.search("open /usr/lib/x86_64-linux-gnu/libc_malloc_debug.so.0.dpkg-new"))


    def test_steps_that_only_set_the_rights_of_a_needed_file_are_not_all_taken(self):
        names = ["open /a", "set rights of /usr/sbin/nginx.dpkg-new", "open /b"]
        self.assertEqual(points.chosen(names, 2), [["open /a", 1], ["open /b", 1]])


class Commands(unittest.TestCase):
    """All that the owner types, with a machine that is not there."""

    def typed(self, how, states):
        """The commands that the owner types when `states` is what dpkg reports, one after the other."""
        typed, states = [], iter(states)
        with mock.patch.multiple(owner, run=lambda *words: typed.append(words) or {"command": "", "code": 0, "said": ""},
                                 packages=lambda: next(states), start_again=lambda: START):
            return typed, owner.all_commands(how)

    def test_a_machine_that_is_repaired_at_once(self):
        typed, done = self.typed("apt", [CLEAN, CLEAN])
        self.assertEqual(typed, [owner.CONFIGURE, owner.UPDATE])
        self.assertEqual(set(done), {"repaired", "again"})

    def test_a_marked_package_is_installed_again_by_its_name(self):
        stuck = {**CLEAN, "audit": {"code": 0, "said": "libc6"}, "versions": {"libc6": "2 iUR"}}
        for how, command in (("unsafe", owner.UPDATE), ("module-unsafe", owner.ADD)):
            typed, done = self.typed(how, [stuck, stuck, stuck, CLEAN])
            self.assertEqual(typed, [owner.CONFIGURE, owner.FIX, command, (*owner.REINSTALL, "libc6"), command])
            self.assertEqual(done["reinstalled"]["marked"], ["libc6"])


class Marked(unittest.TestCase):
    def test_only_a_package_that_dpkg_marks_is_reinstalled(self):
        self.assertEqual(owner.to_reinstall({"broken": [], "versions": {"libc6": "2 iUR", "libc-bin": "1 it", "nginx": "1 iHR", "openssl": "1 ii"}}),
                         ["libc6", "nginx"])


class Broken(unittest.TestCase):
    def test_a_file_of_neither_version_is_found(self):
        with tempfile.TemporaryDirectory() as folder:
            known = Path(folder) / "known"
            old, new = (hashlib.md5(words).hexdigest() for words in (b"old", b"new"))
            known.write_text("".join(f"{told}  {name}\n" for name in "abcde" for told in (old, new))
                             + f"{new}  only-new\n{old}  usr/share/doc/x\n{new}  usr/share/doc/x\n{old}  usr/share/doc/y\n")
            (Path(folder) / "usr/share/doc").mkdir(parents=True)
            (Path(folder) / "usr/share/doc/y").touch()
            for name, words in (("a", b"old"), ("b", b"new"), ("c", b""), ("d", b"ne")):
                (Path(folder) / name).write_bytes(words)
            self.assertEqual(owner.broken(known, folder), ["empty /c", "wrong /d", "missing /e"])


class Names(unittest.TestCase):
    def test_to_remove_what_is_not_there_is_no_step(self):
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "file").touch()
            namer = disk_steps.DiskSteps()
            for number, name, can in ((87, "file", True), (87, "gone", False), (84, "file", False), (84, ".", True), (87, ".", False)):
                with self.subTest((number, name)), mock.patch.object(disk_steps.steps, "_text", return_value=f"{folder}/{name}"):
                    self.assertEqual(namer._can_go(1, number, None, [0]), can)

    def test_a_step_that_comes_more_than_once_is_held_at_the_time_asked_for(self):
        held = []
        namer = disk_steps.DiskSteps(["sync", 2], lambda: held.append(len(rows)))
        rows = []
        with mock.patch.object(disk_steps.DiskSteps, "_call", lambda _, __, number, ___: (number, "")):
            for row in ("sync", "other", "sync", "sync"):
                rows.append(namer.step(1, row, []))
        self.assertEqual(held, [2])  # before the third row, and never again

    def test_letters_drawn_for_a_temporary_name_are_left_out(self):
        for path, name in (("/var/lib/apt/extended_states.Xa81bQ", "/var/lib/apt/extended_states.?"), ("/tmp/a/b", "/tmp/?"),
                           ("/var/cache/apt/pkgcache.bin.sebgpb", "/var/cache/apt/pkgcache.bin.?"),
                           ("//usr/lib/libc.so.6.dpkg-new", "/usr/lib/libc.so.6.dpkg-new"), ("/etc/ld.so.cache~", "/etc/ld.so.cache~")):
            self.assertEqual(disk_steps.plain(path), name)


if __name__ == "__main__":
    unittest.main()
