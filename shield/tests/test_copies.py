"""The copy of a live machine holds its keys, so nothing of it may stay, whatever goes wrong.
Runs anywhere, with a cluster that remembers what it made (fake_cluster.py)."""
import contextlib
import io
import json
import signal
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import rehearse  # noqa: E402
import virtax  # noqa: E402
from fake_cluster import Cluster  # noqa: E402
from nginx import Refused  # noqa: E402

# The four calls that make something, in their order.
MAKES = ("machine_capture", "network_create", "disk_copy", "machine_create")


class Copies(unittest.TestCase):
    def setUp(self):
        self.now = 0.0                            # a clock of our own, so no test has to wait
        clock = mock.Mock(monotonic=lambda: self.now, sleep=self.sleep)
        for patch in (mock.patch.object(virtax, "time", clock), contextlib.redirect_stderr(io.StringIO())):
            patch.__enter__()
            self.addCleanup(patch.__exit__, None, None, None)

    def sleep(self, seconds):
        self.now += seconds

    def copy(self, cluster, inside=lambda copy: None):
        """The refusal, or None when the copy was made and removed."""
        with mock.patch.object(virtax.subprocess, "run", cluster.run):
            try:
                with virtax.Machine(cluster.live).copy() as copy:
                    self.assertNotEqual(copy.name, cluster.live)
                    inside(copy)
            except Refused as error:
                return error
        return None

    def test_nothing_stays_after_a_good_copy(self):
        cluster = Cluster()
        self.assertIsNone(self.copy(cluster))
        self.assertEqual(cluster.things, cluster.before)
        made = [call for call in cluster.calls if call.split()[1] in ("capture", "copy", "create")]
        self.assertEqual(len(made), 4)
        self.assertEqual(len({call.partition("--label ")[2].split()[0] for call in made}), 1)

    def test_it_is_sealed(self):
        cluster = Cluster()
        self.copy(cluster)
        create = next(call for call in cluster.calls if call.startswith("machine create"))
        self.assertIn("--egress eth0=none", create)
        self.assertRegex(create, "--net eth0=network-")

    def test_a_second_disk_is_refused(self):
        cluster = Cluster(disks=("boot", "data"))
        self.assertIn("one disk", str(self.copy(cluster)))
        self.assertEqual(cluster.things, cluster.before)

    def test_nothing_stays_when_a_call_makes_the_thing_and_then_fails_or_is_silent(self):
        for call in MAKES:
            for fault in ("fail", "hang", "late"):
                cluster = Cluster(**{call: fault})
                with self.subTest(call, fault=fault):
                    self.assertIn(call.replace("_", " "), str(self.copy(cluster)))
                    self.assertEqual(cluster.things, cluster.before)

    def test_nothing_stays_when_a_person_stops_it(self):
        for stop in (KeyboardInterrupt(), SystemExit(143)):
            for call in MAKES:
                cluster = Cluster(**{call: stop})
                with self.subTest(call, stop=stop), self.assertRaises(type(stop)):
                    self.copy(cluster)
                self.assertEqual(cluster.things, cluster.before)

    def test_a_stop_while_it_removes_waits_for_the_end_and_is_then_obeyed(self):
        cluster = Cluster()
        plain = cluster.run

        def run(words, **more):
            if words[1:3] == ["machine", "remove"]:
                signal.raise_signal(signal.SIGTERM)
            return plain(words, **more)
        cluster.run = run
        with self.assertRaises(SystemExit) as stop:
            self.copy(cluster)
        self.assertEqual((stop.exception.code, cluster.left()), (143, []))

    def test_two_rehearsals_at_once_do_not_touch_each_other(self):
        cluster = Cluster()

        def other(copy):
            there = dict(cluster.things)
            self.assertIsNone(self.copy(cluster))
            self.assertEqual(cluster.things, there)
            self.assertIn(copy.name, cluster.things)
        self.assertIsNone(self.copy(cluster, other))
        self.assertEqual(cluster.left(), [])

    def test_only_what_carries_the_label_is_removed_even_if_the_list_holds_more(self):
        cluster = Cluster(filters=False)
        self.assertIsNone(self.copy(cluster))
        self.assertEqual(cluster.things, cluster.before)

    def test_what_cannot_be_removed_is_named(self):
        cluster = Cluster(machine_remove="never")
        words = str(self.copy(cluster))
        self.assertEqual([one.partition("-")[0] for one in cluster.left()], ["disk", "machine", "network"])
        for left in cluster.left():
            self.assertIn(left, words)
        self.assertNotIn(cluster.live, words.split())
        self.assertIn("planted", words)

    def test_both_reasons_are_said_when_the_copy_failed_too(self):
        words = str(self.copy(Cluster(machine_create="fail", point_remove="never")))
        self.assertIn("vx machine create: planted", words)
        self.assertIn("still there: point point-", words)

    def test_a_list_without_an_answer_is_not_taken_for_an_empty_one(self):
        cluster = Cluster(point_list="never")
        words = str(self.copy(cluster))
        self.assertIn("it is not known whether a point is left", words)
        self.assertIn("--label team-spirit-rehearsal=", words)

    def test_a_rehearsal_that_leaves_something_ends_with_an_error(self):
        plan = json.dumps({"target": {"process": "nginx", "library": "openssl", "version": "3.0.13"}})
        seen = dict.fromkeys(rehearse.PARTS, {"pid": "7"})
        cluster, out = Cluster(disk_remove="never"), io.StringIO()
        with mock.patch.object(virtax.subprocess, "run", cluster.run), \
                mock.patch.object(rehearse, "parse", lambda _: {"groups": ["a"]}), \
                mock.patch.object(rehearse, "_look", lambda *_: seen), \
                mock.patch.object(rehearse.judge, "problems", lambda *_: []), \
                mock.patch.object(sys, "stdin", io.StringIO(plan)), \
                mock.patch.object(sys, "argv", ["rehearse.py", "-", "--machine", cluster.live, "--dry-run"]), \
                contextlib.redirect_stdout(out):
            self.assertEqual(rehearse.main(), 1)
        report = json.loads(out.getvalue())
        self.assertEqual((report["applied"], len(cluster.left())), (False, 1))
        self.assertIn(cluster.left()[0], report["refused"][0])


if __name__ == "__main__":
    unittest.main()
