"""The reader of the customers' files and the pair of versions, with small records made by hand."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import behind  # noqa: E402
import mix  # noqa: E402
import trials  # noqa: E402

MS = 1_000_000


def visit(at, place, group, who="new", ok=True):
    """A visitor of 10 ms, `at` in ms."""
    return {"c": at, "n": at, "op": "visit", "m": place, "who": who, "kept": False, "group": group,
            "t0": at * MS, "t1": (at + 10) * MS, "ok": ok, "err": None if ok else "lost"}


def order(at, va, vb):
    return {"c": 1, "n": 10_000 + at, "op": "add", "who": "old", "kept": True, "group": mix.OLD,
            "t0": at * MS, "t1": (at + 10) * MS, "ok": True, "err": None, "va": va, "vb": vb}


def mark(at, words):
    return {"c": 0, "n": 20_000 + at, "op": "mark", "t0": at * MS, "t1": at * MS, "name": words}


def site(a, b):
    """Both machines are old for a second. From then on, new customers get `a` and `b`."""
    lines = [mark(0, "begin"), mark(3000, "end")]
    for at in range(0, 2900, 100):
        lines += [visit(at, "a", a if at >= 1000 else mix.OLD), visit(at + 20, "b", b if at >= 1000 else mix.OLD),
                  visit(at + 40, "a", mix.OLD, who="old"), order(at + 60, 1 + (a == mix.NEW and at >= 1000),
                                                                 1 + (b == mix.NEW and at >= 1000))]
    return lines


class Reader(unittest.TestCase):
    def test_it_says_how_the_change_ended(self):
        for a, b, wanted in ((mix.OLD, mix.OLD, "none"), (mix.NEW, mix.NEW, "all"),
                             (mix.NEW, mix.OLD, "mix"), (mix.OLD, mix.NEW, "mix")):
            facts = mix.facts(site(a, b), "begin", "end")
            self.assertEqual(facts["ended"], wanted)
            self.assertEqual(facts["orders_in_a_mix"] > 0, wanted == "mix")
            self.assertEqual(facts["old_after_new"] > 0, wanted == "mix")
            self.assertEqual(facts["failed"], 0)

    def test_old_customers_say_nothing_about_a_machine(self):
        lines = [line for line in site(mix.NEW, mix.NEW) if line["op"] != "visit" or line["who"] == "old"]
        self.assertEqual(mix.facts(lines, "begin", "end")["ended"], "unknown")

    def test_a_machine_that_does_not_answer_is_unknown(self):
        lines = [line for line in site(mix.NEW, mix.NEW) if line.get("m") != "b" or line["t0"] < 2000 * MS]
        self.assertEqual(mix.facts(lines, "begin", "end")["ended"], "unknown")

    def test_a_machine_that_changes_at_the_end_is_unknown(self):
        lines = [*site(mix.NEW, mix.NEW), visit(2950, "b", mix.OLD)]
        facts = mix.facts(lines, "begin", "end")
        self.assertEqual((facts["ended"], facts["old_after_new"]), ("unknown", 1))

    def test_a_lost_customer_is_counted_also_across_a_mark(self):
        for at in (1500, 2995):
            self.assertEqual(mix.facts([*site(mix.NEW, mix.NEW), visit(at, "a", None, ok=False)], "begin", "end")["failed"], 1)

    def test_a_mark_that_is_missing_or_twice_is_unclear(self):
        for lines in (site(mix.OLD, mix.OLD)[1:], [*site(mix.OLD, mix.OLD), mark(5, "begin")]):
            with self.assertRaises(mix.Unclear):
                mix.facts(lines, "begin", "end")

    def test_a_line_that_is_cut_off_is_unclear(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, "visits.jsonl")
            path.write_text(json.dumps(mark(0, "begin"))[:-3])
            with self.assertRaises(mix.Unclear):
                mix.read(path)


class Wanted(unittest.TestCase):
    """What each way may leave behind."""

    def line(self, way, aim, **seen):
        facts = {"ended": "all", "failed": 0, "old_after_new": 0, "orders_in_a_mix": 0, **seen}
        return trials.judged(way, {"aim": aim, "said_done_ns": 1, "as_wanted": None, "why": "", "seen": facts})["as_wanted"]

    def test_the_script_must_leave_a_mix_and_the_change_must_not(self):
        self.assertTrue(self.line("script", "between", ended="mix", orders_in_a_mix=9))
        self.assertFalse(self.line("script", "between", ended="all"))
        self.assertFalse(self.line("change", "between", ended="mix"))
        self.assertTrue(self.line("change", "between", ended="none"))

    def test_a_short_mix_and_a_lost_customer_are_not_allowed(self):
        for fault in ({"orders_in_a_mix": 1}, {"old_after_new": 1}, {"failed": 1}):
            self.assertFalse(self.line("change", "whole", **fault), fault)

    def test_an_end_that_is_not_clear_is_never_good(self):
        self.assertIsNone(self.line("change", "any", ended="unknown"))


class Pair(unittest.TestCase):
    """The two versions in one answer."""

    def pair(self, own, next_one):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(behind, "version", side_effect=own):
            site = behind.SiteBook("a", Path(folder, "orders"), mock.Mock())
            site.peer.ask.return_value = {"v": next_one}
            said = site.pair({"v": 1, "life": "b", "seq": 1})
            return said["va"], said["vb"]

    def test_a_change_between_the_two_looks_is_not_taken_for_a_mix(self):
        self.assertEqual(self.pair([1, 2, 2, 2], 2), (2, 2))

    def test_a_mix_that_stays_is_told(self):
        self.assertEqual(self.pair([2, 2, 2], 1), (2, 1))


if __name__ == "__main__":
    unittest.main()
