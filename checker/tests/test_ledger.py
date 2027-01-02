"""Known totals, and one planted fault for each rule of the ledger.

Other tests use `row` to write a record.
"""
import json
import unittest
from fractions import Fraction as F

from checker import ledger


def row(world, p="1/2", state="passed", **changes):
    """A record. Its parent and its answer follow from the name `world`, unless `changes` gives others."""
    cut = max(world.rfind("."), world.rfind(":"))
    parent, answer = (world[:cut], world[cut + 1:]) if cut > 0 else (None, None)
    return {"world": world, "parent": parent, "answer": answer, "p": p,
            "state": state, "note": "", **changes}


def check(rows):
    return ledger.totals(ledger.read([json.dumps(r) for r in rows]))


def good():
    """A small sound tree. Its totals were calculated by hand."""
    return [row("root:0", "1/3"), row("root:1", "2/3", "running"),
            row("root:1.0", "1/7", "failed"), row("root:1.1", "6/7", "planned")]


class Totals(unittest.TestCase):
    def test_worked_out_by_hand(self):
        self.assertEqual(check(good()), ledger.Totals(F(2, 21), F(1, 3), F(4, 7), F(0)))

    def test_order_does_not_matter(self):
        self.assertEqual(check(good()[::-1]), check(good()))

    def test_unlisted_answers_are_unknown(self):
        self.assertEqual(check([row("root:none", "9/10"), row("root:0", "1/50", "failed")]),
                         ledger.Totals(F(1, 50), F(9, 10), F(2, 25), F(2, 25)))

    def test_unstable_is_unknown(self):
        self.assertEqual(check([row("root:0"), row("root:1", state="unstable")]).unknown, F(1, 2))

    def test_program_without_random_results(self):
        self.assertEqual(check([row("root", "1", "failed")]).failed, 1)

    def test_root_record_may_be_present(self):
        self.assertEqual(check([row("root", "1", "running"), *good()]), check(good()))

    def test_no_rounding_at_64_layers(self):
        rows, name = [], "root:0"
        for depth in range(64):
            rows += [row(name, "1/3", "running" if depth < 63 else "failed"),
                     row(name[:-1] + "1", "2/3")]
            name += ".0"
        self.assertEqual(check(rows), ledger.Totals(F(1, 3**64), 1 - F(1, 3**64), F(0), F(0)))


class PlantedFaults(unittest.TestCase):
    def refused(self, rows, why):
        with self.assertRaises(ledger.Refused) as caught:
            check(rows)
        self.assertIn(why, str(caught.exception))

    def changed(self, index, why, **changes):
        """Changes one record of the good tree, and expects that it is refused because of `why`."""
        rows = good()
        rows[index].update(changes)
        self.refused(rows, why)

    def test_probability(self):
        self.changed(0, "more than 1", p="1/2")
        self.changed(0, "p must be", p="0")
        self.changed(0, "p must be", p="3/2")
        for bad in ("0.5", "-1/2", "1e-1", " 1/2", "", "1/2/3", "½", 0.5, None):
            with self.subTest(p=bad):
                self.changed(0, "exact fraction", p=bad)
        self.changed(0, "divides by zero", p="1/0")

    def test_a_tiny_excess_is_seen(self):
        self.changed(0, "more than 1", p=f"{10**40 + 1}/{3 * 10**40}")

    def test_duplicate_world(self):
        self.refused([*good(), good()[2]], "appears twice")

    def test_lost_parent(self):
        self.refused([good()[0], *good()[2:]], "has children but no record")

    def test_wrong_parent_or_answer(self):
        self.changed(2, "is not parent", parent="root:0")
        self.changed(2, "is not parent", answer="1")
        self.changed(2, "must be text", answer=0)
        self.changed(2, "must be text", parent=None)

    def test_strange_names(self):
        self.refused([{**row("root:0"), "world": "root:", "answer": ""}], "answer ''")
        self.refused([{**row("root:0"), "world": "root:0.1", "answer": "0.1"}], "answer '0.1'")
        self.refused([row("a:b:0")], "is not parent")
        self.refused([row("root:0..1")], "not a root and a list")

    def test_verdict_or_plan_on_a_split_world(self):
        for state in ("passed", "failed", "planned", "unstable"):
            with self.subTest(state=state):
                self.changed(1, "but was split", state=state)

    def test_unknown_state(self):
        self.changed(0, "unknown state", state="done")
        self.changed(0, "unknown state", state=["passed"])

    def test_two_roots(self):
        self.refused([row("a:0"), row("b:1")], "one root")

    def test_root_probability(self):
        self.refused([row("root", "1/2")], "root must have p = 1")

    def test_fields(self):
        self.refused([row("root:0", extra=1)], "exactly these fields")
        missing = row("root:0")
        del missing["note"]
        self.refused([missing], "exactly these fields")
        self.changed(0, "note must be text", note=None)

    def test_broken_lines(self):
        whole = json.dumps(row("root:0"))
        for lines in ([whole[:-5]], [whole, ""], ["[]"], ["[" * 100_000],
                      [whole.replace('"note"', '"state": "failed", "note"')], []):
            with self.subTest(lines=str(lines)[:40]), self.assertRaises(ledger.Refused):
                ledger.read(lines)

    def test_every_bad_line_is_reported(self):
        with self.assertRaises(ledger.Refused) as caught:
            ledger.read(["x", json.dumps(row("root:0")), "y"])
        self.assertEqual([p[:7] for p in caught.exception.problems], ["line 1:", "line 3:"])

    def test_claim_finds_a_lost_or_changed_verdict(self):
        claim = (F(2, 21), F(1, 3), F(4, 7))
        self.assertEqual(ledger.claim_problems(check(good()), claim), [])
        lost = check([r for r in good() if r["state"] != "failed"])
        self.assertEqual(len(ledger.claim_problems(lost, claim)), 2)  # F and U
