"""Every check of summary.py is tripped here by a record that should trip it.
Run: python3 -m unittest discover -s demo/instant/tests"""

import contextlib
import io
import json
import random
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import summary  # noqa: E402
from look import short_hash  # noqa: E402

STEPS = ["open x", "stop master", "let run master"]
END = {"agent_in": [True] * 3, "on": True, "files": "ff"}


def steps_of(names):
    """The steps of an upgrade as instant.py notes them: how many, and their hash."""
    return {"count": len(names), "hash": short_hash("\n".join(names))}


def fact(number, names, answer, point):
    """What instant.py notes of one save. `point` names the saved instant."""
    return {"step": number, "name": names[number - 1], "answer": answer, "marker": f"m{point}", "changed": [],
            "state": f"s{point}", "found": {"upgrade": ["S held by 7: 61", "t held by 7: 101"],
                                            "nginx": ["t held by 9: -1 0x1 0x2", "S held by 0: 232"]}}


class Case(unittest.TestCase):
    """A folder for records, and the names of the checks that failed."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def file(self, name, futures, more=()):
        """Writes a .worlds file. `futures`: (world, passed, words, facts)"""
        rows = [{"world": "root", "parent": None, "answer": None, "state": "running", "note": ""}]
        rows += [{"world": world, "parent": "root", "state": "passed" if passed else "failed",
                  "note": f"{words}\n{json.dumps(facts)}"} for world, passed, words, facts in futures]
        path = self.folder / f"{name}.worlds"
        path.write_text("".join(json.dumps(row) + "\n" for row in [*rows, *more]))
        return path

    def bad(self, said):
        self.assertEqual(said["ok"], all(one["ok"] for one in said["checks"].values()))
        return {name for name, one in said["checks"].items() if not one["ok"]}


class Walk(Case):
    def said(self, change=lambda futures: None, more=(), quiet=True):
        """What summary.py says of a good walk in which `change` has changed something."""
        futures = []
        for number in range(1, len(STEPS) + 1):
            for answer in (1, 2, *([0] if number == len(STEPS) else [])):
                facts = {"here": fact(number, STEPS, answer, number),
                         "here_steps": steps_of(STEPS[:number] if answer == 1 else STEPS)}
                futures.append([f"w{number}.{answer}", True, "words", {**facts, **({} if answer == 1 else {"ending": END})}])
        change(futures)
        control = self.file("control", [("root", quiet, "not killed", {"here_steps": steps_of(STEPS), "ending": END})])
        return summary.walk(STEPS, control, [self.file("walk", futures, more)])

    def test_a_good_walk(self):
        said = self.said()
        self.assertEqual(self.bad(said), set())
        self.assertEqual((said["instants"], said["with_nginx_held"]), (3, 3))
        self.assertEqual(said["goes_on"], {"passed": 4, "futures": 4})

    def test_a_kill_that_fails_is_a_result_and_not_a_broken_test(self):
        def change(futures):
            futures[2][1] = False
        said = self.said(change)
        self.assertEqual((self.bad(said), said["killed_here"]["failed_at"]), (set(), [2]))

    def trips(self, name, change=lambda futures: None, **more):
        self.assertEqual(self.bad(self.said(change, **more)), {name})

    def test_a_hidden_crash_is_no_pass(self):
        def change(futures):
            futures[0][3]["crash"] = {"hidden": True}
            futures[2][3]["crash"] = {"hidden": False}
        self.assertEqual(self.said(change)["false_passes"], 1)

    def test_each_check_trips(self):
        def moved(futures):
            futures[0][3]["here"]["changed"] = ["nginx"]

        def another_state(futures):
            futures[0][3]["here"]["state"] = "other"

        def nobody_held(futures):
            futures[0][3]["here"]["found"]["upgrade"] = ["S held by 7: 61"]

        def another_step(futures):
            futures[0][3]["here"]["name"] = "close x"

        def no_kill(futures):
            del futures[0]

        def another_point(futures):
            futures[0][3]["here"]["marker"] = "of another save"

        def another_end(futures):
            futures[1][3]["ending"] = {**END, "on": False}

        def another_way(futures):
            futures[1][3]["here_steps"] = steps_of(STEPS[:2])

        self.trips("as_saved", moved)
        self.trips("as_saved", another_state)
        self.trips("half_done", nobody_held)
        self.trips("half_done", another_step)
        self.trips("both_ways", no_kill)
        self.trips("both_ways", another_point)
        self.trips("ends_like_undisturbed", another_end)
        self.trips("ends_like_undisturbed", another_way)
        self.trips("undisturbed", quiet=False)
        self.trips("a_verdict_in_each", more=[{"world": "w9", "parent": "root", "state": "running", "note": ""}])


class Points(Case):
    def strata(self, runners, places, copies, how):
        """Made-up runners: the (passed, all) of each point. `how` says how many copies pass."""
        dice = random.Random(3)
        found = []
        for _ in range(runners):
            found.append([])
            for _ in range(places):
                luck = dice.random() < 0.1
                found[-1].append((how(dice, luck, copies), copies))
        return found

    def test_decided_before(self):
        strata = self.strata(3, 40, 20, lambda dice, luck, copies: copies * luck)
        self.assertEqual(summary.decided(strata)["answer"], "before the save")

    def test_decided_after(self):
        strata = self.strata(3, 40, 20, lambda dice, luck, copies: sum(dice.random() < 0.1 for _ in range(copies)))
        self.assertEqual(summary.decided(strata)["answer"], "after the save")

    def test_both(self):
        strata = self.strata(3, 40, 20, lambda dice, luck, copies: luck and copies - 3)
        self.assertEqual(summary.decided(strata)["answer"], "before and after the save")

    def test_runners_that_differ_are_not_points_that_differ(self):
        strata = [[(p, 20) for p in row] for row in ([9, 11, 10, 8, 12, 10], [0] * 6)]
        self.assertEqual(summary.decided(strata)["answer"], "after the save")

    def test_how_often_chance_alone_does_it_is_counted_with_the_real_result(self):
        # Two points of two futures: dealt again, they are as uneven in one of three ways.
        shuffles = summary.SHUFFLES
        found = summary.by_chance([[(2, 2), (0, 2)]])
        self.assertAlmostEqual(found, 1 / 3, delta=0.05)
        self.assertAlmostEqual(found * (shuffles + 1), round(found * (shuffles + 1)), 6)
        # Nothing can be less uneven than this, and no number of shuffles shows a chance of zero.
        self.assertEqual(summary.by_chance([[(1, 2), (1, 2)]]), 1)
        self.assertEqual(summary.by_chance([[(20, 20), (0, 20), (0, 20), (0, 20)]]), 1 / (shuffles + 1))

    def test_too_few(self):
        self.assertEqual(summary.decided([[(1, 20), (0, 20)]])["answer"], "too few to say")
        self.assertEqual(summary.decided([[(0, 20), (0, 20)]])["answer"], "no difference seen")

    def test_words_of_several_lines(self):
        self.assertEqual(summary.apart('Traceback:\n  a\n{"place": 1}'), ("Traceback:\n  a", {"place": 1}))
        self.assertEqual(summary.apart("no facts"), ("no facts", {}))

    def test_times_of_a_crash(self):
        found = [{"crash": {"gone": gone, "verdict": 1}} for gone in (3, 1, None, 2)] + [{}]
        self.assertEqual(summary.crash_times(found), {"gone": [1, 2, 3], "verdict": [1, 1, 1]})

    def test_from_records(self):
        def rows(state):
            return [(f"w{place}.{copy}", copy < 8, "words",
                     {"place": place, "copy": {**fact(3, STEPS, copy, place), "state": state(place, copy)}})
                    for place in range(3) for copy in range(16)]
        said = summary.points([self.file("1--a", rows(lambda place, copy: place))])
        self.assertEqual((said["ok"], said["points"], said["answer"]), (True, 3, "after the save"))
        said = summary.points([self.file("1--a", rows(lambda place, copy: copy))])
        self.assertEqual(self.bad(said), {"as_saved"})


class Lines(Case):
    def test_a_future_without_a_verdict_is_kept(self):
        silent = {"world": "w9", "parent": "w8", "state": "running", "note": ""}
        split = {**silent, "world": "w8", "parent": "root"}
        path = self.file("a", [("w1", True, "words", {"place": 1})], [split, silent])
        found = list(summary.lines([path]))
        self.assertEqual([(one["world"], one["state"], one.get("facts")) for one in found],
                         [("w1", "passed", {"place": 1}), ("w9", "running", None)])


class Pairs(Case):
    AGAIN = ["open y", "write y"]

    def said(self, change=lambda futures: None):
        """What summary.py says of good pairs in which `change` has changed something."""
        futures = [["w0", True, "not killed", {"first": fact(2, STEPS, 0, 2)}]]
        for first in (1, 2):
            for again in (1, 2, 0):
                number = again or 2
                facts = {"first": fact(first, STEPS, 1, first),
                         "again": fact(number, self.AGAIN, int(again > 0), f"{first}.{number}"),
                         "again_steps": steps_of(self.AGAIN[:again] if again else self.AGAIN)}
                futures.append([f"w{first}.{again}", True, "words", facts])
        change(futures)
        return summary.pairs([self.file("pairs", futures)])

    def test_good_pairs(self):
        said = self.said()
        self.assertEqual(self.bad(said), set())
        self.assertEqual((said["first_kills"], said["two_kills"]["futures"]), ([1, 2], 4))

    def test_plain_processes_are_compared(self):
        def compared(change=lambda rows: None):
            self.said()
            rows = [{"number": f"{first},{again}", "passed": True, "note": "words"} for first in (1, 2) for again in (1, 2)]
            change(rows)
            plain = self.folder / "pairs.plain"
            plain.write_text("".join(json.dumps(row) + "\n" for row in rows))
            return self.bad(summary.compare(plain, [self.folder / "pairs.worlds"]))
        self.assertEqual(compared(), set())
        self.assertEqual(compared(lambda rows: rows[0].update(passed=False)), {"the_same"})
        self.assertEqual(compared(lambda rows: rows.pop()), {"all_tried"})

    def test_a_first_kill_without_one_whole_second_upgrade_proves_nothing(self):
        one = {"again_steps_killed": False}
        self.assertEqual(summary._second(3, [one, one]), ["after step 3: 2 second upgrades ended"])
        self.assertEqual(summary._second(3, []), ["after step 3: 0 second upgrades ended"])

    def test_a_pair_that_fails_is_named(self):
        def change(futures):
            futures[2][1] = False
        said = self.said(change)["two_kills"]
        self.assertEqual((said["passed"], said["failing"]), (3, [{"first": 1, "again": 2, "words": "words"}]))

    def test_each_check_trips(self):
        def a_pair_is_missing(futures):
            del futures[1]

        def another_step(futures):
            futures[1][3]["again"]["name"] = "close y"

        def moved(futures):
            futures[1][3]["again"]["changed"] = ["files"]

        self.assertEqual(self.bad(self.said(a_pair_is_missing)), {"every_step"})
        self.assertEqual(self.bad(self.said(another_step)), {"every_step"})
        self.assertEqual(self.bad(self.said(moved)), {"as_saved"})



class Command(Case):
    """The command itself: its exit code says to the scripts if the whole test is good."""

    def main(self, *words):
        with contextlib.redirect_stdout(io.StringIO()) as said:
            return summary.main(*map(str, words)), said.getvalue()

    def rows(self, state):
        return [(f"w{place}.{copy}", copy < 8, "words", {"place": place, "copy": {**fact(3, STEPS, copy, place), "state": state(place, copy)}})
                for place in range(3) for copy in range(16)]

    def test_a_check_that_trips_ends_it_with_an_error(self):
        for state, code in ((lambda place, copy: place, 0), (lambda place, copy: copy, 1)):
            ended, said = self.main("points", self.file("1--a", self.rows(state)))
            self.assertEqual((ended, json.loads(said)["ok"]), (code, not code))

    def test_a_walk_and_a_comparison_are_given_their_files(self):
        steps, plain = self.folder / "steps.json", self.folder / "plain"
        steps.write_text(json.dumps(STEPS))
        plain.write_text("")
        control = self.file("control", [("root", True, "not killed", {"here_steps": steps_of(STEPS), "ending": END})])
        ended, said = self.main("walk", steps, control, self.file("walk", []))
        self.assertEqual((ended, json.loads(said)["steps"]), (1, 3))
        ended, said = self.main("compare", plain, self.file("pairs", []))
        self.assertEqual((ended, json.loads(said)["tried"]), (0, 0))

    def test_only_pairs_with_two_kills_are_listed_to_be_tried_again(self):
        def both(first, again, answer):
            return {"first": fact(first, STEPS, 1, 1), "again": fact(again, STEPS, answer, 2)}
        path = self.file("pairs", [("a", True, "w", both(1, 2, 1)), ("b", True, "w", both(3, 1, 1)), ("c", True, "w", both(1, 3, 2)),
                                   ("d", True, "w", {"first": fact(2, STEPS, 1, 1)})])
        self.assertEqual(self.main("list", path), (0, "1,2\n3,1\n"))
        ended, said = self.main("lines", path)
        self.assertEqual((ended, [json.loads(line)["world"] for line in said.splitlines()]), (0, ["a", "b", "c", "d"]))

if __name__ == "__main__":
    unittest.main()
