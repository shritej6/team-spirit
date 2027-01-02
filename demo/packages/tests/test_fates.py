"""packages.py from its base to its records, on the stand-in for Virtax of demo/power.
Run: python3 -m unittest discover -s demo/packages/tests

What guest.py and owner.py would say comes from the state of the stand-in's machines:
only which fate is judged by what, and what becomes of it, is tested here."""
import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE.parents[1] / "power"), str(HERE.parents[1] / "power/tests")]
import packages  # noqa: E402
import power  # noqa: E402
import virtax  # noqa: E402

OLD = {"libc6": "1 ii", "nginx": "1 ii"}
NEW = {"libc6": "2 ii", "nginx": "2 ii"}
STEPS = ["open /a", "write /b", "open /a"]
START = {"runs": True, "new": {"good": 8}, "code": 0, "said": ""}
DOWN = {"runs": False, "new": {}, "code": 1, "said": "no such symbol"}


def found(versions):
    """What owner.packages finds when everything is in order, with these versions."""
    return {"audit": {"code": 0, "said": ""}, "damaged": [], "broken": [], "files": {}, "versions": versions}


class Virtax(virtax.Virtax):
    """More `faults`:
      the update fails        also when nobody holds or kills it
      customers are cut off   by a kill
      nginx does not start    after a power cut
      nothing holds           no machine ever comes to its step"""

    def begin(self):
        base = super().begin()
        self.machines[base]["notes"]["ready"] |= {"before": {"versions": OLD}, "newest": NEW,
                                                  "module": {"module": "2 ii"}}
        return base

    def told(self, machine, name, value):
        """What guest.py does with an order and with the word on its fate."""
        notes = machine["notes"]
        notes[name] = value
        if name == "order" and value.get("only_steps"):
            notes["result"] = {"names": STEPS, "ended": int("the update fails" in self.faults), "said": "why"}
        elif name == "order" and "nothing holds" not in self.faults:
            notes["held"] = round(self.uptime(machine), 2)
        elif name == "fate":
            cut = value == "kill" and "customers are cut off" in self.faults
            notes["result"] = {
                "boot": notes["ready"]["boot"], "boot_now": machine["kernel"], "ended": "killed" if value == "kill" else 0,
                "customers": {"old": {"cut off" if cut else "good": 9}, "runs": True, "new": {"good": 8}, "download": []},
                **self.owner(START, OLD if value == "kill" else NEW)}

    def owner(self, start, versions):
        """What the owner finds and does, when every repair works."""
        clean = {**found(NEW), "start": START}
        return {"start": start, "found": found(versions), "repaired": {**clean, "commands": [{}]},
                "again": {**clean, "command": {"code": 0, "said": ""}}}

    def act(self, kind, verb, names, options, command):
        if verb == "start":
            self.machines[names[0]].update(phase="running", **self.started() | {"notes": {}})
            return {}
        if verb == "stop":
            self.machines[names[0]]["ended"] = True
        return super().act(kind, verb, names, options, command)

    def inside(self, machine, command):
        if "/opt/packages/owner.py" not in command:
            return super().inside(machine, command)
        ended = machine.get("ended", False)
        down = "nginx does not start" in self.faults and not ended
        return {"boot": machine["kernel"], "memory_notes": sorted(machine["notes"]),
                **self.owner(DOWN if down else START, NEW if ended else OLD)}


class Fates(unittest.TestCase):
    def whole(self, *faults, how="apt", part="1", of="1", most="3"):
        """{(number, age, fate): row} of a whole run, and how it ended."""
        self.virtax = Virtax(*faults)
        self.virtax.replace(self)
        before = power.AGES, power.SOON
        self.addCleanup(lambda: vars(power).update(AGES=before[0], SOON=before[1]))
        base = self.virtax.begin()
        with tempfile.TemporaryDirectory() as folder, contextlib.redirect_stdout(io.StringIO()):
            self.ended = None
            try:
                packages.main(folder, base, how, most, part, of, parallel="1")
            except SystemExit as error:
                self.ended = str(error)
            finally:
                self.assertEqual(list(self.virtax.machines), [base], "every copy is removed")
                self.assertEqual(self.virtax.points, {})
            self.plan = json.loads((Path(folder) / f"{how}-{part}.steps").read_text())
            lines = (Path(folder) / f"{how}-{part}.jsonl").read_text().splitlines()
        rows = {(row["number"], row["age"], row["fate"]): row for row in map(json.loads, lines)}
        self.assertEqual(len(rows), len(lines), "a machine has two records")
        return rows

    def states(self, rows, fate):
        """Every state that the machines of this fate ended in."""
        return {row["state"] for row in rows.values() if row["fate"] == fate}

    def test_every_step_has_every_fate_and_the_control(self):
        rows = self.whole()
        self.assertEqual(self.plan, {"all": STEPS, "chosen": [["open /a", 1], ["write /b", 1], ["open /a", 2]]})
        self.assertEqual(set(rows), {(0, 0, "restart")} | {(number, age, fate) for number in (1, 2, 3)
                                                          for age, fates in packages.FATES.items() for fate in fates})
        self.assertEqual({row["state"] for row in rows.values()}, {"passed"}, rows)
        self.assertEqual([(rows[3, 0, "kill"][name]) for name in ("step", "time")], ["open /a", 2])
        self.assertEqual(rows[1, 0, "power"]["facts"]["notes"], ["all old"])
        self.assertEqual(rows[1, 0, "end"]["facts"]["notes"], ["all new"])

    def test_a_point_that_stays_loses_no_verdict_and_ends_the_run_with_an_error(self):
        with contextlib.redirect_stderr(io.StringIO()) as said:
            rows = self.whole("points stay at first")
        (point,) = {row["left_over"] for row in rows.values() if "left_over" in row}
        self.assertIn(point, self.ended)
        self.assertEqual(set(rows), set(self.whole()))
        self.assertIsNone(self.ended)
        self.assertIn(f"left over: point {point}: ", said.getvalue())

    def test_the_control_has_its_disk_written_before_it_is_stopped(self):
        asked = []
        update = mock.Mock(to_its_end=lambda _, then: then("m1"), look=lambda _, said: said)
        with mock.patch.multiple(power, inside=lambda *words: asked.append(words), vx=lambda *words: asked.append(words)):
            packages.clean_restart(update, "a world")
        self.assertEqual(asked, [("m1", "sync"), ("machine", "stop", "m1", "--wait"), ("machine", "start", "m1", "--wait")])
        update.owner.assert_called_once_with("m1")

    def test_each_save_is_as_old_as_its_row_says(self):
        self.whole(most="1")
        for age, at in zip(packages.AGES, self.virtax.ages, strict=True):
            self.assertAlmostEqual(age, at, delta=0.5)

    def test_a_fault_of_one_fate_fails_that_fate_alone(self):
        rows = self.whole("customers are cut off")
        self.assertEqual([self.states(rows, fate) for fate in ("kill", "power", "end", "restart")],
                         [{"failed"}, {"passed"}, {"passed"}, {"passed"}])
        self.assertIn("a customer from before: 9 times cut off", rows[1, 0, "kill"]["words"])

    def test_a_server_that_does_not_come_up_again_fails_the_power_cut_alone(self):
        rows = self.whole("nginx does not start")
        self.assertEqual([self.states(rows, fate) for fate in ("kill", "power", "end", "restart")],
                         [{"passed"}, {"failed"}, {"passed"}, {"passed"}])
        self.assertIn("nginx does not start before the repair: no such symbol", rows[1, 0, "power"]["words"])

    def test_a_copy_that_lost_its_memory_gives_no_verdict_with_memory(self):
        rows = self.whole("copies start anew")
        self.assertEqual([self.states(rows, fate) for fate in ("kill", "end", "power")], [{"unknown"}, {"unknown"}, {"passed"}])

    def test_a_step_that_is_never_reached_is_unknown_in_every_fate(self):
        rows = self.whole("nothing holds", most="1")
        self.assertEqual({key: row["state"] for key, row in rows.items() if key[0]},
                         {(1, age, fate): "unknown" for age, fates in packages.FATES.items() for fate in fates})
        self.assertEqual(len(rows[1, 0, "kill"]["troubles"]), power.TRIES)

    def test_an_update_that_fails_undisturbed_is_no_test_of_a_kill(self):
        with self.assertRaisesRegex(power.Broken, "ended with 1: why"):
            self.whole("the update fails")

    def test_the_parts_together_hold_each_step_once(self):
        held = [{key[0] for key in self.whole(part=part, of="2")} for part in "12"]
        self.assertEqual(held, [{0, 2}, {1, 3}])

    def test_a_planted_change_has_no_control(self):
        self.assertNotIn((0, 0, "restart"), self.whole(how="config"))

    def test_with_its_module_nginx_is_new_and_the_rest_stays_old(self):
        ready = {"boot": "a", "before": {"versions": OLD}, "newest": NEW, "module": {"module": "2 ii"}}
        self.assertEqual(packages.Update(None, "base", "module", ready).newest, {"libc6": "1 ii", "nginx": "2 ii", "module": "2 ii"})
        self.assertEqual(packages.Update(None, "base", "apt", ready).newest, NEW)


if __name__ == "__main__":
    unittest.main()
