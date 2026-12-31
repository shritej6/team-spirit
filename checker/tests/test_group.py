"""Groups of machines: one record for the group, whichever machine asked."""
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
    def check(self, rows, machines, kind, *flags, options=()):
        with tempfile.TemporaryDirectory() as folder:
            export = Path(folder, "export")
            export.write_text("".join(json.dumps(r) + "\n" for r in rows))
            # The shell gives each run a new socket: a killed program leaves its own behind.
            start = f'rm -f "$2"; exec {sys.executable} {PAIR} "$@"'
            words = []
            for machine in machines:
                run = start if machine in ("receiver", "fair") else start.partition("; ")[2]
                words += ["--", "sh", "-c", run, "sh", machine, str(Path(folder, "s")), *flags]
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = main(["--group", kind, *options, str(export), *words])
        return code, json.loads(out.getvalue() or "{}"), err.getvalue()

    def coins(self, rows, *flags, settle="0.05"):
        return self.check(rows, ["fair", "tilted"], "own", *flags, options=["--settle", settle])

    def teleport(self, rows, *flags):
        # Only one of the two can ask at any moment, so there is nothing to wait for.
        return self.check(rows, ["sender", "receiver"], "shared", *flags,
                          options=["--settle", "0.01"])

    def problem(self, why, result):
        self.assertEqual(result[:2], (1, {}))
        self.assertIn(why, result[2])

    def test_teleportation_between_two_machines(self):
        code, report, _ = self.teleport(teleport_rows())
        self.assertEqual((code, report["repeated"], report["F"], report["P"]), (0, 4, "0", "1"))
        code, report, _ = self.teleport(teleport_rows(True), "--forget-z")
        self.assertEqual((code, report["F"]), (0, "1/2"))

    def test_a_correction_left_out_is_seen(self):
        self.problem("the ledger says passed, the repeated run failed",
                     self.teleport(teleport_rows(), "--forget-z"))

    def test_a_lost_answer_is_seen(self):
        self.problem("asks for more than the 1 recorded",
                     self.teleport([row("root:0"), row("root:1")]))

    def test_machines_with_their_own_register_are_not_linked(self):
        result = self.check(teleport_rows(), ["sender", "receiver"], "own",
                            options=["--settle", "0.01"])
        self.assertEqual(result[0], 1)

    def test_either_machine_may_have_asked_first(self):
        expected = str(F(ONE, 2**41))
        for order in (("fair", "tilted"), ("tilted", "fair")):
            with self.subTest(order=order):
                code, report, problems = self.coins(coin_rows(*order))
                self.assertEqual((code, report.get("F")), (0, expected), problems)

    def test_a_machine_that_asks_late_may_have_been_first(self):
        rows = [world for world in coin_rows("tilted", "fair") if world["world"] in ("root:0", "root:0.0")]
        code, report, problems = self.coins(rows, "--fault=slow", settle="0.1")
        self.assertEqual((code, report.get("repeated")), (0, 1), problems)

    def test_a_wrong_chance_fits_no_order(self):
        rows = coin_rows("tilted", "fair")
        rows[0]["p"], rows[1]["p"] = "1/4", "3/4"
        self.problem("tried 2 orders", self.coins(rows))

    def test_a_changed_verdict_fits_no_order(self):
        rows = coin_rows("tilted", "fair")
        rows[-1]["state"] = "failed"
        self.problem("the ledger says failed", self.coins(rows))

    def test_two_verdicts_that_differ(self):
        rows = coin_rows("fair", "tilted")
        self.problem("different verdicts", self.coins(rows, "--fault=two"))

    def test_no_machine_gives_a_verdict(self):
        self.problem("stopped without a verdict",
                     self.coins(coin_rows("fair", "tilted"), "--fault=mute"))

    def test_a_group_needs_two_programs(self):
        for words in (["x"], ["x", "--", "true"], ["x", "--", "true", "--"]):
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                main(["--group", "own", *words])
