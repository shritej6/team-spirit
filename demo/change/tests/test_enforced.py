"""Does the count of demo/change/enforced.py find an old answer, and nothing else?
Run: python3 -m unittest discover -s demo/change/tests"""
import contextlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import enforced

DONES = [(10.0, 2), (20.0, 3)]


class OldAfter(unittest.TestCase):
    def test_an_old_answer_is_old_only_when_it_was_asked_for_after_done(self):
        rows = [[9.9, 1, "x"], [10.0, 1, "x"], [10.1, 2, "x"], [19.0, 3, "x"], [20.1, 3, "x"]]
        self.assertEqual(enforced.old_after(rows, DONES), [])

    def test_one_old_answer_is_found_among_new_ones_in_any_order(self):
        rows = [[21.0, 3, "x"], [20.5, 2, "x"], [20.4, 3, "x"], [10.1, 1, "x"]]
        self.assertEqual(enforced.old_after(rows, DONES), [[10.1, 1, "x"], [20.5, 2, "x"]])


class Notes(unittest.TestCase):
    def test_a_line_that_is_half_written_is_read_later(self):
        with tempfile.TemporaryDirectory() as folder:
            log = Path(folder) / "a.jsonl"
            log.write_text('[1.0, 1, "x"]\n[2.0, 1,', encoding="utf-8")
            notes = enforced.Notes(log)
            self.assertEqual(notes.read(), [[1.0, 1, "x"]])
            with log.open("a", encoding="utf-8") as out:
                out.write(' "x"]\n')
            self.assertEqual(notes.read(), [[1.0, 1, "x"], [2.0, 1, "x"]])
            notes.file.close()


class Judge(unittest.TestCase):
    """The records of a run, read again by the program."""

    def ran(self, **more):
        rows = {"a": [[1.0, 1, "x"], [12.0, 2, "x"]], "b": [[1.0, 1, "y"]], "c-a": [[12.0, 2, "x"]], "c-b": [[12.0, 2, "y"]]} | more
        with tempfile.TemporaryDirectory() as folder:
            for name, lines in (rows | {"done": [[10.0, 2]]}).items():
                (Path(folder) / f"{name}.jsonl").write_text("".join(json.dumps(line) + "\n" for line in lines), encoding="utf-8")
            done = subprocess.run([sys.executable, "-B", enforced.__file__, "judge", folder], capture_output=True, text=True, check=False)
        return done.returncode, json.loads(done.stdout)

    def test_it_finds_an_old_answer_and_a_machine_that_lost_its_memory(self):
        code, row = self.ran()
        self.assertEqual((code, row["done"], row["answers"], row["lives_kept"]), (0, 1, 5, True))
        self.assertEqual(self.ran(b=[[12.0, 1, "y"]])[0], 1, "an old answer after done")
        self.assertEqual(self.ran(b=[[12.0, 2, "z"]])[0], 1, "another life")


class Rest(unittest.TestCase):
    def test_a_caller_rests_while_the_hold_is_there_and_then_goes_on(self):
        asked = []

        def ask(*_, **__):
            asked.append(hold.exists())
            raise OSError if len(asked) < 3 else KeyboardInterrupt

        def sleep(seconds):               # the pauses of the caller: each looks at the hold once
            naps.append(seconds)
            if seconds == enforced.PAUSE:
                hold.touch()
            elif naps.count(seconds) % 3 == 0:
                self.assertTrue(hold.with_name("a.rests").exists())
                hold.unlink()

        naps = []
        with tempfile.TemporaryDirectory() as folder:
            hold = Path(folder) / "hold"
            with (mock.patch.object(enforced.urllib.request, "urlopen", ask), mock.patch.object(enforced.time, "sleep", sleep),
                  self.assertRaises(KeyboardInterrupt)):
                enforced.call("c:1", "a", str(hold))
            self.assertFalse(hold.with_name("a.rests").exists())
        self.assertEqual(asked, [False] * 3, "it never asks while the hold is there")


class Caller(unittest.TestCase):
    """The program as the site starts it, with a machine of its own on this computer."""

    def test_it_notes_the_answers_of_a_machine_and_of_the_one_behind_it(self):
        enforced_py = str(Path(enforced.__file__))
        with (subprocess.Popen([sys.executable, "-c", enforced.PROGRAM], stderr=subprocess.DEVNULL) as machine,
              tempfile.TemporaryDirectory() as folder):
            try:
                for more in ([""], ["localhost", f"{folder}/hold"]):
                    with subprocess.Popen([sys.executable, "-B", enforced_py, "call", "127.0.0.1:8000", *more],
                                          stdout=subprocess.PIPE, text=True) as caller:
                        try:
                            row = json.loads(caller.stdout.readline())
                        finally:
                            caller.terminate()
                    self.assertEqual(row[1], 1)
            finally:
                machine.terminate()


class Practice:
    """A site whose command says what `codes` has, and whose callers noted `old`."""

    def __init__(self, codes, waiting, old=()):
        self.codes, self.waiting, self.old, self.ids = list(codes), waiting, list(old), {}

    def begin(self, _):
        return {"id": "change_1", "members": [{"machine": "a", "copy": "a2"}]}

    def on(self, _):
        return "worker-0"

    def commit(self, *_):
        code = self.codes.pop(0)
        return code, {"state": "committed" if code else "done", "waitingFor": self.waiting if code else []}

    def judged(self):
        return {"answers": 9, "old": {"a": self.old}, "lives_kept": True}


class Frozen(unittest.TestCase):
    def ran(self, site, status=2):
        with (mock.patch.object(enforced, "worker") as worker, mock.patch.object(enforced, "vx", return_value=(status, {})),
              contextlib.redirect_stdout(io.StringIO()) as out):
            good = enforced.frozen(site, None)
        self.assertEqual(worker.call_args_list, [mock.call(1, "off"), mock.call(1, "on")])
        self.assertEqual(json.loads(out.getvalue())["good"], good)
        return good

    def test_a_silent_server_must_be_named_and_done_must_come_later(self):
        self.assertTrue(self.ran(Practice([2, 0], ["worker-1"])))
        self.assertFalse(self.ran(Practice([2, 0], [])), "nobody was named")
        self.assertFalse(self.ran(Practice([0, 0], [])), "done was said too early")
        self.assertFalse(self.ran(Practice([2, 2], ["worker-1"])), "done never came")
        self.assertFalse(self.ran(Practice([2, 0], ["worker-1"]), status=0), "the status said done")
        self.assertFalse(self.ran(Practice([2, 0], ["worker-1"], [[3, 1, "x"]])), "an old answer came")


class Changes(unittest.TestCase):
    def ran(self, old=()):
        site = Practice([0, 0], [], old)
        site.ids, site.dones = {letter: letter for letter in "abc"}, []
        site.answered = lambda _: None
        site.on = {"a": "worker-0", "b": "worker-1", "c": "worker-1"}.get
        commit = site.commit
        site.commit = lambda *words: (site.dones.append((1.0, 2)), commit(*words))[1]
        with contextlib.redirect_stdout(io.StringIO()) as out:
            good = enforced.changes(site, 2)
        return good, json.loads(out.getvalue().splitlines()[-1])

    def test_each_way_from_c_is_counted_when_it_crosses_servers(self):
        good, row = self.ran()
        self.assertTrue(good)
        self.assertEqual(row["across_servers"], {"c-a": 2, "c-b": 0})

    def test_one_old_answer_is_enough_to_fail(self):
        self.assertFalse(self.ran([[3, 1, "x"]])[0])


if __name__ == "__main__":
    unittest.main()
