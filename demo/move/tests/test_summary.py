"""What summary.py takes for a pass, and that each broken promise is found.
Run: python3 -m unittest discover -s demo/move/tests"""
import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import summary  # noqa: E402


def window(**other):
    return {"alive": 2, "kept": 2, "answers": 5, "answered_since": 2, "longest_s": 0.1, "new": 1,
            "longest_new_s": 0.1, "groups": {"X25519": 1}, "wrong_pages": 0, "lost": [], **other}


def step(number, held=0, **during):
    moved = {"from": "worker-0", "to": "worker-1", "seconds": 1.5, "called_off": []}
    return {"what": "step", "number": number, "step": "write a file", "nginx_held": held, "moved": moved,
            "before": window(), "during": window(**during), "seen": {"changed": []}}


GOOD = [
    {"what": "begin", "how": "now", "way": "move", "customers": window()},
    step(1), step(2, held=1, answered_since=None, longest_s=9.0),
    {"what": "end", "code": 0, "steps": ["a", "b"], "main_process": True, "same_start": True, "same_processes": True,
     "customers": window(), "later": window(groups={summary.NEW: 1})}]


class Judge(unittest.TestCase):
    def broken(self, at, *path, value):
        """The run with one value changed. Returns what the judge finds wrong."""
        rows = copy.deepcopy(GOOD)
        place = rows[at]
        for name in path[:-1]:
            place = place[name]
        place[path[-1]] = value
        found = summary.judge(rows)
        self.assertEqual(found["passed"], not found["wrong"])
        return " ".join(found["wrong"])

    def test_a_good_run_passes_and_is_counted(self):
        found = summary.judge(GOOD)
        self.assertEqual((found["passed"], found["wrong"]), (True, []))
        self.assertEqual((found["moves"], found["stops"], found["stops_with_nginx_held"]), (2, 2, 1))
        self.assertEqual(found["longest_wait_in_a_move_s"], [0.1, 0.1])     # not the one with nginx held

    def test_each_broken_promise_is_found(self):
        for at, path, value, words in (
                (1, ("moved", "to"), "worker-0", "not moved"),
                (1, ("seen", "changed"), ["nginx"], "changed: nginx"),
                (1, ("during", "answered_since"), 1, "1 of 2 old customers"),
                (2, ("before", "wrong_pages"), 1, "wrong pages"),
                (3, ("code",), 1, "ended with 1"),
                (3, ("same_processes",), False, "started again"),
                (3, ("later", "groups"), {"X25519": 1}, "key exchange"),
                (3, ("later", "groups"), {}, "key exchange"),
                (3, ("later", "lost"), ["old customer 1: reset"], "1 customers lost")):
            with self.subTest(words):
                self.assertIn(words, self.broken(at, *path, value=value))

    def test_a_run_without_an_end_does_not_pass(self):
        self.assertFalse(summary.judge(GOOD[:-1])["passed"])


if __name__ == "__main__":
    unittest.main()
