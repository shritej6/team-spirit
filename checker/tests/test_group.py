"""Groups of machines: one record for the group, whichever machine asked.

The programs are those of pair.py. Right records must repeat, and a changed one must not.
"""
import contextlib
import io
import json
import sys
import tempfile
import unittest
from fractions import Fraction as F
from pathlib import Path

from checker.__main__ import main
from checker.qsim import SQRT2
from checker.tests.test_ledger import row
from checker.tests.test_replay import teleport_rows

PAIR = str(Path(__file__).with_name("pair.py"))
ONE = round((2 - SQRT2) / 4 * 2**40)  # the tilted coin, rounded as the device rounds it
CHANCE = {"fair": [F(1, 2)] * 2, "tilted": [1 - F(ONE, 2**40), F(ONE, 2**40)]}


def coin_rows(first, second):
    """Two coins. `first` is the machine whose question split the group first."""
    rows = [row(f"root:{a}", str(CHANCE[first][a]), "running") for a in (0, 1)]
    for a in (0, 1):
        for b in (0, 1):
            coins = {first: a, second: b}
            failed = coins["tilted"] == 1 and coins["fair"] == 0
            rows.append(row(f"root:{a}.{b}", str(CHANCE[second][b]),
                            "failed" if failed else "passed"))
    return rows


class Groups(unittest.TestCase):
    def check(self, rows, *machines, settle="0.05"):
        """Each of `machines` holds the arguments of pair.py."""
        with tempfile.TemporaryDirectory() as folder:
            export = Path(folder, "export")
            export.write_text("".join(json.dumps(r) + "\n" for r in rows))
            words = [word for machine in machines
                     for word in ("--", sys.executable, PAIR, *machine.split())]
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = main(["--group", "--settle", settle, str(export), *words])
        return code, json.loads(out.getvalue() or "{}"), err.getvalue()

    def coins(self, rows, fault="", settle="0.05"):
        return self.check(rows, f"fair {fault}", f"tilted {fault}", settle=settle)

    def problem(self, why, result, code=1):
        self.assertEqual(result[:2], (code, {}))
        self.assertIn(why, result[2])

    def test_teleportation_between_two_machines(self):
        code, report, _ = self.check(teleport_rows(), "sender", "receiver")
        self.assertEqual((code, report["repeated"], report["F"], report["P"]), (0, 4, "0", "1"))
        code, report, _ = self.check(teleport_rows(True), "sender", "forgetful")
        self.assertEqual((code, report["F"]), (0, "1/2"))

    def test_a_correction_left_out_is_seen(self):
        self.problem("the ledger says passed, the repeated run failed",
                     self.check(teleport_rows(), "sender", "forgetful"))

    def test_a_lost_answer_is_seen(self):
        self.problem("asks for more than the 1 recorded",
                     self.check([row("root:0"), row("root:1")], "sender", "receiver"))

    def test_a_qubit_that_another_machine_holds(self):
        self.problem("machine 0 touches qubits [1]", self.check([row("root", "1")], "thief", "idle"))

    def test_a_message_to_no_machine(self):
        self.problem("no machine 2", self.check([row("root", "1")], "lost", "idle"))

    def test_machines_that_all_wait_for_a_message(self):
        self.problem("without a verdict", self.check([row("root", "1")], "idle", "idle"), 2)

    def test_either_machine_may_have_asked_first(self):
        expected = str(F(ONE, 2**41))
        for order in (("fair", "tilted"), ("tilted", "fair")):
            with self.subTest(order=order):
                code, report, problems = self.coins(coin_rows(*order))
                self.assertEqual((code, report.get("F")), (0, expected), problems)

    def test_a_machine_that_asks_late_may_have_been_first(self):
        rows = [world for world in coin_rows("tilted", "fair") if world["world"] in ("root:0", "root:0.0")]
        code, report, problems = self.coins(rows, "slow", settle="0.1")
        self.assertEqual((code, report.get("repeated")), (0, 1), problems)

    def test_a_wrong_chance_fits_no_order(self):
        rows = coin_rows("tilted", "fair")
        rows[0]["p"], rows[1]["p"] = "1/4", "3/4"
        self.problem("tried 2 orders", self.coins(rows))

    def test_a_changed_verdict_fits_no_order(self):
        rows = coin_rows("tilted", "fair")
        rows[-1]["state"] = "failed"
        self.problem("the ledger says failed", self.coins(rows))

    def test_any_machine_may_have_given_the_first_verdict(self):
        """`fair` says fail and `tilted` pass, and the record may hold either."""
        for state in ("passed", "failed"):
            rows = [row("root:0", state="running"), row("root:0.1", str(CHANCE["tilted"][1]), state)]
            code, _, problems = self.coins(rows, "two")
            self.assertEqual(code, 0, problems)

    def test_no_machine_gives_a_verdict(self):
        self.problem("stopped without a verdict",
                     self.coins(coin_rows("fair", "tilted"), "mute"), 2)

    def test_a_group_needs_two_programs(self):
        for words in (["x"], ["x", "--", "true"], ["x", "--", "true", "--"]):
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                main(["--group", *words])
