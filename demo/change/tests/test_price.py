"""The price of a change that nothing disturbs: the script and `vx change` by one definition."""
import contextlib
import gzip
import io
import json
import sys
import tarfile
import tempfile
import types
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import kill  # noqa: E402
import pack  # noqa: E402
import price  # noqa: E402
import stock  # noqa: E402
import wave  # noqa: E402

SECOND = 10 ** 9


def answer(at, a, b, n=1, wait=0.01, ok=True, op="add"):
    return {"op": op, "n": n, "t0": int((at - wait) * SECOND), "t1": int(at * SECOND), "ok": ok, "va": a, "vb": b}


def look(at, version, machine="c"):
    return {"m": machine, "ok": True, "t0": int(at * SECOND) - 1, "t1": int(at * SECOND), "v": version}


class Price(unittest.TestCase):
    def test_a_change_is_over_when_the_customers_have_seen_all_three_new(self):
        answers = [answer(1, 1, 1), answer(3, 2, 1, 2), answer(4, 2, 2, 3)]
        found = price.round_of(answers, [look(3, 1), look(6, 2), look(5, 2, "d")], 2 * SECOND)
        self.assertEqual((found["took"], found["mixed"]), (4.0, 1))

    def test_an_old_answer_after_a_new_one_moves_the_end(self):
        found = price.round_of([answer(3, 2, 2), answer(4, 1, 1, 2), answer(5, 2, 2, 3)], [look(3, 2)], 2 * SECOND)
        self.assertEqual(found["took"], 3.0)

    def test_a_round_that_never_became_new_is_refused(self):
        with self.assertRaises(SystemExit):
            price.round_of([answer(3, 2, 1)], [look(3, 2)], 2 * SECOND)

    def test_lost_and_repeated_orders_and_the_longest_wait(self):
        last = {**answer(9, 2, 2, None, op="all"), "a": [1, 1, 2], "b": [1, 2]}
        found = price.round_of([answer(2.5, 1, 1, wait=5), answer(6, 2, 2, wait=2), answer(7, 2, 2, 2, ok=False), last], [look(6, 2)], 2 * SECOND)
        self.assertEqual((found["lost"], found["repeated"], found["wait"]), (1, 1, 5.0))

    def test_the_names_and_the_95th_percentile(self):
        rounds = [{"took": float(n), "wait": n / 100, "lost": 0, "repeated": 0, "mixed": 0} for n in range(1, 31)]
        found = price.names("SCRIPT", rounds)
        self.assertEqual([found[f"PRICE_SCRIPT_{name}"] for name in ("ROUNDS", "MEDIAN", "P95", "LONGEST", "WAIT", "WAIT_MEDIAN", "MIXED")],
                         [30, "15.5 s", "29.0 s", "30.0 s", "300 ms", "155 ms", 0])


class Undisturbed(unittest.TestCase):
    def test_nothing_is_killed_and_each_round_commits(self):
        made = [kill.undisturbed(7, number, ("worker",)) for number in range(1, 200)]
        self.assertEqual({(plan.kind, plan.asked, plan.aim) for plan in made}, {("none", "commit", None)})

    def test_the_script_upgrades_the_same_machines_as_the_change(self):
        for all_named, want in ((True, ["ma", "mb", "mc"]), (False, ["ma", "mb"])):
            trial = types.SimpleNamespace(work="w", machines={"a": "ma", "b": "mb", "c": "mc", "d": "md"},
                                          place=types.SimpleNamespace(change=("x",)), options=types.SimpleNamespace(all_named=all_named))
            words = stock.Stock.caller_words(trial, "caller-1")
            self.assertEqual(words[words.index("w") + 1:words.index("--")], want)

    def test_the_wave_gives_both_sides_the_same_rounds(self):
        group = {"count": 1, "minutes": 1, "how": "named", "moment": "none", "trials": 15}
        rows = wave.matrix({"seed": 1, "build": "b", "runners": [{"what": "stock", **group}, {"what": "one", **group}]})
        self.assertEqual([(row["how"], row["prefix"]) for row in rows],
                         [("--all-named --moment none --trials 15", "pricestock1"), ("--all-named --moment none --trials 15", "priceone2")])


class Pack(unittest.TestCase):
    def folder(self, text):
        whole = tempfile.TemporaryDirectory()
        self.addCleanup(whole.cleanup)
        folder = Path(whole.name) / "trials-one1"
        folder.mkdir()
        with gzip.open(folder / "answers-one1-001.jsonl.gz", "wt") as file:
            file.write(text)
        return folder

    def test_the_same_records_give_the_same_file(self):
        folder = self.folder('{"ok": true}\n')
        made = []
        for name in ("x.tar.xz", "y.tar.xz"):
            made.append(folder.parent / name)
            pack.pack(folder, made[-1])
            (folder / "answers-one1-001.jsonl.gz").touch()
        self.assertEqual(made[0].read_bytes(), made[1].read_bytes())
        with tarfile.open(made[0]) as file:
            self.assertEqual(file.getnames(), ["trials-one1/answers-one1-001.jsonl.gz"])

    def test_an_id_or_an_address_is_refused_also_inside_a_compressed_file(self):
        for secret in ("mch_0123456789", "10.64.0.5", "/home/somebody/x", "/Users/somebody/x"):
            folder = self.folder(json.dumps({"err": secret}))
            with self.assertRaises(SystemExit), contextlib.redirect_stdout(io.StringIO()):
                pack.pack(folder, folder.parent / "x.tar.xz")
            self.assertFalse((folder.parent / "x.tar.xz").exists())


if __name__ == "__main__":
    unittest.main()
