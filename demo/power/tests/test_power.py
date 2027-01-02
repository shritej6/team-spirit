"""The parts of demo/power one by one: the rules, the planted fault, the notes between
machine and host, the tries, and each check of summary.py.
Run: python3 -m unittest discover -s demo/power/tests"""
import json
import re
import socket
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import after  # noqa: E402
import inside  # noqa: E402
import rules  # noqa: E402
import power  # noqa: E402
import summary  # noqa: E402
import torn  # noqa: E402

GOOD = {"boot": "second", "memory_notes": [], "nginx_runs": True, "nginx_said": "", "page": "good",
        "key_exchange": ["X25519"], "shield_says": "old", "again": [], "loose": "absent",
        "journal": ["EXT4-fs (vda): recovery complete"], "left_over": []}


class Judge(unittest.TestCase):
    def test_the_old_state_that_can_be_upgraded_again_is_right(self):
        self.assertEqual(rules.wrong(GOOD, "first"), [])

    def test_each_planted_fact_is_found(self):
        for change, word in (({"nginx_runs": False, "nginx_said": "no events"}, "no events"),
                             ({"page": "wrong page"}, "wrong page"), ({"page": "cut off"}, "cut off"),
                             ({"key_exchange": [rules.NEW]}, "nobody did"),
                             ({"shield_says": "new"}, "the shield says 'new'"),
                             ({"again": ["cannot be run again"]}, "cannot be run again")):
            with self.subTest(change):
                (found,) = rules.wrong({**GOOD, **change}, "first")
                self.assertIn(word, found)

    def test_a_machine_that_kept_its_memory_gets_no_verdict(self):
        for facts, boot in ((GOOD, "second"), ({**GOOD, "memory_notes": ["held"]}, "first")):
            with self.assertRaises(ValueError):
                rules.wrong(facts, boot)

    def test_a_copy_with_another_start_did_not_keep_its_memory(self):
        self.assertTrue(rules.kept_memory({"boot": "a", "boot_now": "a"}))
        self.assertFalse(rules.kept_memory({"boot": "a", "boot_now": "b"}))


class OnDisk(unittest.TestCase):
    def test_each_state_of_a_file_that_was_being_written(self):
        for words, state in ((b"", "empty"), (bytes(4), "zeros"), (b"ab", "short"), (b"abxx", "wrong bytes"),
                             (b"abcd", "whole")):
            self.assertEqual(after.compared(words, b"abcd"), state)


class Page(unittest.TestCase):
    """After a power cut a new customer's page is compared with what the disk had."""

    def serve(self, page, status=b"200 OK"):
        """A customer's connection to a server that answers once with `page`."""
        with socket.create_server(("127.0.0.1", 0)) as server:
            ours = socket.create_connection(server.getsockname(), 5)
            theirs, _ = server.accept()
        self.addCleanup(ours.close)
        self.addCleanup(theirs.close)
        theirs.sendall(b"HTTP/1.1 %s\r\nContent-Length: %d\r\n\r\n%s" % (status, len(page), page))
        client = inside.mission.Client.__new__(inside.mission.Client)
        client.socket = ours
        return client

    def test_the_page_of_the_setup_is_good_and_nothing_else_is(self):
        setup = (Path(after.__file__).parents[1] / "upgrade/setup.sh").read_text()
        (page,) = re.findall(r'^echo "(.*)" >/var/www/html/index.html$', setup, re.MULTILINE)
        page = page.encode() + b"\n"
        for client, seen in ((self.serve(page), "good"), (self.serve(b"another\n"), "wrong page"),
                             (self.serve(page, b"404 Not Found"), "wrong page")):
            self.assertEqual(inside.mission.ask(client, after.page_expected()), seen)


class Torn(unittest.TestCase):
    def test_the_file_is_half_there_between_its_writes_and_whole_at_the_end(self):
        with tempfile.TemporaryDirectory() as folder:
            file, seen = Path(folder) / "file", []
            file.write_bytes(b"12345678")
            write = torn.os.write

            def watched(number, words):
                seen.append(file.read_bytes())
                return write(number, words)
            with mock.patch.object(torn.os, "write", watched):
                torn.rewrite(file)
            self.assertEqual([*seen, file.read_bytes()], [b"", b"1234", b"12345678"])


class Note(unittest.TestCase):
    def test_a_note_as_the_machine_writes_it_is_read_with_the_clock(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(inside, "NOTES", Path(folder)):
            inside.tell("held", 5.83)
            said = (Path(folder) / "held").read_text() + "12.30 4.5\n"
        with mock.patch.object(power, "inside", return_value=said):
            self.assertEqual(power.note("m", "held"), (5.83, 12.3))

    def test_a_program_that_broke_gives_no_verdict(self):
        with mock.patch.object(power, "inside", return_value=json.dumps("Traceback\nwhy") + "\n"):
            with self.assertRaisesRegex(power.Broken, "why"):
                power.note("m", "held")


class Undo(unittest.TestCase):
    """The regression test of a fault in the shield that this experiment found (docs/POWER.md)."""

    def test_undo_works_when_the_upgrade_was_killed_before_it_filled_its_control_file(self):
        with tempfile.TemporaryDirectory() as folder:
            server = inside.mission.Server.__new__(inside.mission.Server)
            server.home = Path(folder)
            server.control.write_bytes(b"")       # opened, and killed before the write
            server.set_mode(0)


class Verdict(unittest.TestCase):
    def test_no_verdict_after_three_tries_is_unknown(self):
        call = mock.Mock(side_effect=power.Broken("silent"))
        said = power.verdict("x", call)
        self.assertEqual((said["state"], call.call_count, said["troubles"]), ("unknown", 3, ["silent"] * 3))

    def test_a_second_try_counts_and_the_trouble_is_kept(self):
        said = power.verdict("x", mock.Mock(side_effect=[power.Broken("silent"), (False, "bad", {})]))
        self.assertEqual((said["state"], said["troubles"]), ("failed", ["silent"]))


class Asked(unittest.TestCase):
    """A machine that was just started is asked until it answers."""

    def ask(self, *codes):
        """Asks a machine whose `vx` ends with these codes, one after the other. The last one stays."""
        left, clock = list(codes), [0.0]

        def run(words, **_):
            self.words = words
            code = left.pop(0) if len(left) > 1 else left[0]
            return mock.Mock(returncode=code, stdout="" if code else "here", stderr="not yet")

        def sleep(seconds):
            clock[0] += seconds
        self.clock = clock
        with mock.patch.object(power.subprocess, "run", run), \
                mock.patch.object(power, "time", mock.Mock(monotonic=lambda: clock[0], sleep=sleep)):
            return power.answers("m1")

    def test_it_needs_a_moment(self):
        self.assertEqual(self.ask(1, 1, 0), "here")
        self.assertEqual(self.words, ["vx", "machine", "exec", "m1", "--no-terminal", "--", "true"])

    def test_one_that_never_answers_is_an_error_after_a_time(self):
        with self.assertRaisesRegex(power.ClusterError, "not yet"):
            self.ask(1)
        self.assertAlmostEqual(self.clock[0], power.SOON, delta=0.5)


class Summary(unittest.TestCase):
    """A good run is made first. Each test then breaks one thing in it."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder, self.rows = Path(folder.name), []
        for how in (*summary.REAL, summary.UNDO, *summary.PLANTED):
            (self.folder / f"{how}.steps").write_text('["a step"]')
            for number in (0, 1):
                for age in power.ages(how):
                    for fate in summary.FATES:
                        self.rows.append({"how": how, "number": number, "step": "a step", "age": age, "fate": fate,
                                          "state": "passed", "words": "fine", "facts": GOOD})
        self.rows.append({"how": "clean restart", "number": 0, "step": "", "age": 0, "fate": "restart",
                          "state": "passed", "words": "fine", "facts": GOOD})
        self.fail("cut", "kill", "4 old connections cut off")
        self.fail("config", "power", "nginx does not start: no events")
        self.fail("page", "power", "a new customer: wrong page")
        self.fail("part", "power", "the upgrade cannot be run again: x")

    def fail(self, how, fate, words, state="failed"):
        """Changes the verdict of one fate at step 1."""
        row = next(row for row in self.rows if (row["how"], row["number"], row["fate"]) == (how, 1, fate))
        row.update(state=state, words=words)

    def said(self):
        (self.folder / "all-1.jsonl").write_text("".join(json.dumps(row) + "\n" for row in self.rows))
        return summary.summarize(self.folder)

    def test_a_good_run_is_ok_and_says_which_fate_fails(self):
        self.fail("before", "kill", "4 old connections cut off")
        said = self.said()
        self.assertTrue(said["ok"], said["checks"])
        self.assertIn(("before", 1, "only the kill fails"),
                      [(one["how"], one["number"], one["became"]) for one in said["not_both_pass"]])
        self.assertEqual(said["on_the_disk"]["0"]["journal_recovered"], said["on_the_disk"]["0"]["machines"])

    def test_the_rows_of_the_second_test_may_be_in_the_same_folder(self):
        alone = self.said()
        (self.folder / "sleep-now-1.jsonl").write_text('{"how": "now", "number": 1, "way": "hibernate"}\n')
        self.assertEqual(self.said(), alone)

    def test_what_breaks_each_check(self):
        for how, fate, words, state, check in (
                ("now", "power", "bad", "failed", "fixed_upgrade_passes"),
                ("now", "kill", "silent", "unknown", "every_machine_has_a_verdict"),
                ("undo", "kill", "undo does not work: x", "failed", "undo_works"),
                ("undo", "power", "undo does not work: x", "failed", "undo_works"),
                ("cut", "kill", "fine", "passed", "planted_kill_fault_found"),
                ("config", "power", "fine", "passed", "planted_start_fault_found"),
                ("config", "kill", "bad", "failed", "planted_start_fault_found"),
                ("page", "power", "fine", "passed", "planted_page_fault_found"),
                ("part", "power", "fine", "passed", "planted_part_fault_found")):
            with self.subTest(check):
                self.setUp()
                self.fail(how, fate, words, state)
                said = self.said()
                self.assertFalse(said["checks"][check])
                self.assertFalse(said["ok"])

    def test_two_records_of_one_machine_are_never_joined(self):
        self.rows.append(dict(self.rows[0]))
        with self.assertRaisesRegex(SystemExit, "two records"):
            self.said()

    def test_a_missing_machine_or_control_is_seen(self):
        self.rows.pop(0)
        self.rows = [row for row in self.rows if row["fate"] != "restart"]
        said = self.said()["checks"]
        self.assertFalse(said["every_step_has_both_fates"])
        self.assertFalse(said["clean_restart_passes"])


if __name__ == "__main__":
    unittest.main()
