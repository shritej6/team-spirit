"""The change that waits in the middle: its customers, its verdict, and each check of slept.py.
Run: python3 -m unittest discover -s demo/power/tests"""
import json
import sys
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import asleep  # noqa: E402
import slept  # noqa: E402

CLOCKS = {"before": {"uptime": 5.0, "hour": 100.0}, "after": {"uptime": 5.5, "hour": 110.0}}


def row(how, number, way, seconds, state="passed", words="finished; nobody cut off"):
    """One line as sleep.py writes it."""
    away = {"phase_then": "hibernated", "hibernate_s": 0.2, "wake_s": 0.1} if way == "hibernate" else {}
    return {"how": how, "number": number, "step": "x", "way": way, "seconds_away": seconds, "state": state,
            "words": words, "facts": {"end": "finished", "clocks": CLOCKS, "traffic": {"longest_s": 0.1}, **away}}


class Traffic(unittest.TestCase):
    def test_a_busy_customer_does_not_reach_nginx_s_own_limit(self):
        self.assertLess((max(slept.SECONDS) + 30) / asleep.BETWEEN, 1000)

    def test_customers_who_lose_their_connection_are_counted(self):
        busy = SimpleNamespace(page="p", old=["a", "b"])
        with mock.patch.object(asleep.mission, "Customers", return_value=busy), \
                mock.patch.object(asleep.mission, "ask", lambda client, page: "good" if client == "a" else "cut off"):
            said = asleep.Traffic("a server").end()
        self.assertEqual((said["customers"], len(said["failed"])), (2, 1))
        self.assertIn("cut off", said["failed"][0])


class Change(unittest.TestCase):
    """A change that was held with its machine, and then went on to a good end."""

    def run_it(self, *lost):
        """Its verdict, when the customers in `lost` have no connection any more."""
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        (Path(folder.name) / "go on").write_text("true")
        customers = asleep.mission.Customers.__new__(asleep.mission.Customers)
        customers.address, customers.page, customers.old, customers.ports = "x", "p", ["a", "b", "c"], [1, 2, 3]
        customers.after, customers.newly, customers.main_process = Counter(), Counter(), lambda: []
        busy = SimpleNamespace(end=lambda: {"customers": 2, "failed": []})
        server = SimpleNamespace(processes=lambda: [1, 2])
        ask = mock.Mock(side_effect=lambda client, page, port: "cut off" if client in lost else "good")
        with mock.patch.object(asleep.inside, "NOTES", Path(folder.name)), \
                mock.patch.object(asleep, "clocks", lambda: {"uptime": 1.0, "hour": 1.0}), \
                mock.patch.object(asleep, "Traffic", lambda server: busy), \
                mock.patch.object(asleep, "ended", lambda *_: ("finished", [])), \
                mock.patch.object(asleep.mission.steps, "Namer", asleep.mission.steps.Namer), \
                mock.patch.object(asleep.mission.steps, "run", lambda *_, **__: (["x"], 0)), \
                mock.patch.multiple(asleep.mission, Server=lambda master: server, ask=ask, ask_new=lambda *_: "good"):
            return asleep.run(customers, 1, {"how": "now", "number": 0}, ["x"])

    def test_nobody_cut_off_passes(self):
        self.assertEqual(self.run_it()[:2], (True, "finished; nobody cut off"))

    def test_a_connection_that_waited_and_was_lost_fails_it(self):
        passed, words, _ = self.run_it("b")
        self.assertFalse(passed)
        self.assertIn("1 of 3 old connections cut off", words)


class Slept(unittest.TestCase):
    """A good run is made first. Each test then breaks one thing in it."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        (self.folder / "now.steps").write_text('["a step"]')
        self.rows = [row("now", number, way, seconds) for number in (0, 1)
                     for way in slept.WAYS for seconds in slept.SECONDS]
        self.rows.append(row("cut", 1, "hibernate", 1, "failed", "4 old connections cut off"))

    def said(self):
        (self.folder / "sleep-all-1.jsonl").write_text("".join(json.dumps(one) + "\n" for one in self.rows))
        return slept.summarize(self.folder)

    def test_a_good_run(self):
        said = self.said()
        self.assertTrue(said["ok"], said["checks"])
        self.assertEqual(said["table"][1]["machine_hour_went_on_s"], {"median": 10.0, "most": 10.0})

    def test_a_failed_pause_is_a_result_and_no_error(self):
        self.rows[3].update(state="failed", words="1 of 4 busy customers: cut off after 5.0 s")
        said = self.said()
        self.assertTrue(said["ok"])
        self.assertEqual(said["not_passed"][0]["way"], "pause")

    def test_what_breaks_each_check(self):
        for change, check in (
                (lambda: self.rows.pop(0), "every_step_was_tried"),
                (lambda: self.rows.append(self.rows[0]), "every_step_was_tried"),  # one of them twice
                (lambda: self.rows.__setitem__(1, self.rows[0]), "every_step_was_tried"),  # in the place of another
                (lambda: self.rows[0].update(state="unknown", facts=None), "every_machine_has_a_verdict"),
                (lambda: self.rows[0]["facts"].update(phase_then="running"), "the_machines_did_hibernate"),
                (lambda: self.rows[0].update(state="failed"), "fixed_upgrade_passes_hibernated"),
                (lambda: self.rows[-1].update(state="passed"), "planted_fault_found")):
            with self.subTest(check):
                self.setUp()
                change()
                said = self.said()
                self.assertFalse(said["checks"][check])
                self.assertFalse(said["ok"])


if __name__ == "__main__":
    unittest.main()
