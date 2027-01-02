"""A machine that came back without its memory must be red, whichever of the four it is."""
import contextlib
import gzip
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import memory  # noqa: E402
import trial  # noqa: E402


class Memory(unittest.TestCase):
    def check(self, cold=None, state="done", promise="memory", silent=None, told=None):
        """One trial from 10 to 20, in which `cold` answers at 30 with another life."""
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path, life = Path(folder.name), lambda letter, at: "new" if letter == cold and at > 20 else "old"
        row = {"trial": "one1-001", "promise": promise, "state": state, "began_ns": 10, "hit_ns": 15, "said_done_ns": 20, "memory_lost": told}
        (path / "trials.jsonl").write_text(json.dumps(row) + "\n", encoding="utf-8")
        answers = [{"ok": True, "t1": at, "life": life("a", at), "life_b": life("b", at)} for at in (5, 30)]
        others = [{"m": letter, "ok": True, "t1": at, "life": life(letter, at)} for at in (5, 30) for letter in "cd"
                  if not (letter == silent and at > 20)]
        for name, lines in (("answers", answers), ("others", others)):
            with gzip.open(path / f"{name}-one1-001.jsonl.gz", "wt") as file:
                file.writelines(json.dumps(line) + "\n" for line in lines)
        with contextlib.redirect_stdout(io.StringIO()) as said:
            return memory.main([folder.name]), said.getvalue()

    def test_kept_memory_is_good(self):
        self.assertEqual(self.check()[0], 0)

    def test_each_machine_that_started_cold_is_named_in_both_ends(self):
        for state in ("done", "aborted"):
            for letter in "abcd":
                code, said = self.check(letter, state)
                self.assertEqual(code, 1)
                self.assertIn(f'RED one1-001, {state}: memory {{"cold": ["{letter}"]}}', said)

    def test_the_word_of_virtax_is_enough(self):
        self.assertEqual(self.check(told=["b"])[0], 1)

    def test_a_machine_that_nobody_heard_is_no_pass(self):
        self.assertEqual(self.check(silent="c")[0], 1)

    def test_it_is_counted_and_not_red_where_memory_is_not_promised(self):
        code, said = self.check("a", promise="no mix")
        self.assertEqual((code, said.split()[0]), (0, "COUNTED"))

    def test_what_status_says_of_each_member_is_kept(self):
        letters = {"m1": "a", "m2": "b"}
        members = [{"machine": "m1", "memoryKept": True}, {"machine": "m2", "memoryKept": False}]
        self.assertEqual(trial.forgot(members, letters), ["b"])
        self.assertEqual(trial.forgot(members[:1], letters), [])
        self.assertIsNone(trial.forgot([{"machine": "m1"}], letters))      # nobody said anything


if __name__ == "__main__":
    unittest.main()
