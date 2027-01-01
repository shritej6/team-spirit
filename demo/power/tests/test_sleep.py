"""python3 -m unittest discover -s demo/power/tests"""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import asleep  # noqa: E402
import slept  # noqa: E402

CLOCKS = {"before": {"uptime": 5.0, "hour": 100.0}, "after": {"uptime": 5.5, "hour": 110.0}}


def row(how, number, way, seconds, state="passed", words="finished; nobody cut off"):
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


class Slept(unittest.TestCase):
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
