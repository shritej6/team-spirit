"""The numbers that we publish must come from whole runs, and may not look better than they are."""
import gzip
import json
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import numbers_out  # noqa: E402

SECOND = 10 ** 9
RUN = "https://example.test/runs/1"


def row(name, **fields):
    """The fields of a trial that the numbers need."""
    return {"trial": name, "kind": "none", "asked": "commit", "state": "done", "because": None, "hit_ns": None,
            "began_ns": 10 * SECOND, "said_done_ns": None, "promise": "memory", "build": "b1", "helped": [], "ended": True, **fields}


class Numbers(unittest.TestCase):
    def folder(self, name, rows, waits=(1,), verdicts=None, lost=0):
        """A folder as a runner leaves it: each trial was decided 5 seconds after its begin."""
        whole = tempfile.TemporaryDirectory()
        self.addCleanup(whole.cleanup)
        folder = Path(whole.name) / name
        folder.mkdir()
        (folder / "trials.jsonl").write_text("".join(json.dumps(one) + "\n" for one in rows), encoding="utf-8")
        each = []
        for one in rows:
            answers = [{"n": n, "ok": True, "t0": 11 * SECOND, "t1": int((11 + wait) * SECOND)} for n, wait in enumerate(waits)]
            answers += [{"n": 99, "ok": False, "t0": 11 * SECOND, "t1": 12 * SECOND}] * lost
            answers = [{"life": "l", "life_b": "l", **line} for line in [*answers, {"n": 98, "ok": True, "t0": 20 * SECOND, "t1": 20 * SECOND}]]
            others = [{"m": letter, "ok": True, "t1": 20 * SECOND, "life": one.get("life", "l") if letter == "c" else "l"} for letter in "ccd"]
            others[0]["life"] = "l"
            one.pop("life", None)
            for what, lines in (("answers", answers), ("others", others)):
                with gzip.open(folder / f"{what}-{one['trial']}.jsonl.gz", "wt") as file:
                    file.writelines(json.dumps(line) + "\n" for line in lines)
            (folder / f"steps-{one['trial']}.txt").write_text(
                f"{15 * SECOND} change step=decided id={one['trial']} member=a side=new\n", encoding="utf-8")
            each.append({"trial": one["trial"], "verdict": "passed", "broken": [], "unknown": {}, **(verdicts or {}).get(one["trial"], {})})
        (folder / "judge.json").write_text(json.dumps({"each": each}), encoding="utf-8")
        return folder

    def value(self, folder, name):
        return numbers_out.numbers([(RUN, folder)], "b1")[name]

    def test_each_number_is_text_and_names_its_run(self):
        # The template takes the number 0 for a gap.
        found = self.value(self.folder("trials-one1", [row("one1-001")]), "MIXES")
        self.assertEqual(found, {"value": "0", "run": RUN})

    def test_kills_and_losses_of_servers_are_apart_and_mixes_are_of_all(self):
        rows = [row("one1-001", kind="worker", hit_ns=11 * SECOND), row("one1-002", kind="power", hit_ns=11 * SECOND), row("one1-003")]
        folder = self.folder("trials-two1", rows, verdicts={"one1-002": {"broken": ["R2"], "verdict": "failed"}})
        self.assertEqual([self.value(folder, name)["value"] for name in ("KILLS", "SERVER_LOSSES", "MIXES", "SERVER_MIXES")],
                         ["1", "1", "1", "1"])

    def test_a_machine_that_forgot_is_counted(self):
        folder = self.folder("trials-one1", [row("one1-001"), row("one1-002", life="another")])
        self.assertEqual(self.value(folder, "MEMORY_LOST")["value"], "1")

    def test_a_trial_that_nobody_could_judge_is_told(self):
        folder = self.folder("trials-one1", [row("one1-001")], verdicts={"one1-001": {"unknown": {"R2": "no last read"}, "verdict": "unknown"}})
        self.assertEqual(self.value(folder, "MIXES")["value"], "0 (1 not known)")

    def test_only_worker_kills_before_the_decision_can_cancel(self):
        rows = [row("one1-001", kind="worker", hit_ns=14 * SECOND, state="aborted", because="a could not be held"),
                row("one1-002", kind="worker", hit_ns=14 * SECOND), row("one1-003", kind="worker", hit_ns=16 * SECOND),
                row("one1-004", kind="worker", hit_ns=14 * SECOND, asked="abort", state="aborted", because="asked")]
        folder = self.folder("trials-one1", rows)
        self.assertEqual([self.value(folder, name)["value"] for name in ("CANCELLED_BY_WORKER", "WORKER_KILLS_BEFORE_DECISION")], ["1", "2"])

    def test_waits_are_rounded_up_and_lost_requests_counted(self):
        rows = [row("one1-001"), row("one1-002", kind="worker", hit_ns=14 * SECOND)]
        found = numbers_out.numbers([(RUN, self.folder("trials-one1", rows, waits=(1, 2.31), lost=2))], "b1")
        self.assertEqual([found[name]["value"] for name in ("WAIT_NO_KILL", "WAIT_MAX", "LOST")], ["2.4 s", "2.4 s", "4"])

    def test_the_stock_control_is_apart(self):
        rows = [row("stock1-001", kind="caller", hit_ns=14 * SECOND, state="no change", build=None)]
        found = numbers_out.numbers([(RUN, self.folder("trials-stock1", rows, waits=(0.0213,)))], "b1")
        self.assertEqual(found, {"STOCK_LOST": {"value": "0", "run": RUN}, "STOCK_WAIT": {"value": "22 ms", "run": RUN}})

    def test_another_build_and_a_trial_without_a_verdict_are_refused(self):
        with self.assertRaises(SystemExit):
            self.value(self.folder("trials-one1", [row("one1-001", build="b2")]), "MIXES")
        folder = self.folder("trials-one1", [row("one1-001")])
        (folder / "judge.json").write_text('{"each": []}', encoding="utf-8")
        with self.assertRaises(SystemExit):
            self.value(folder, "MIXES")

    def test_a_price_round_without_a_length_is_refused_and_not_left_out(self):
        folder = self.folder("trials-priceone1", [row("priceone1-001")])
        for version, good in ((2, True), (1, False)):
            answers = [{"op": "add", "n": 1, "ok": True, "t0": 11 * SECOND, "t1": 13 * SECOND, "va": 2, "vb": 2, "life": "l", "life_b": "l"}]
            others = [{"m": "c", "ok": True, "t0": 11 * SECOND, "t1": 14 * SECOND, "v": version, "life": "l"}]
            for name, lines in (("answers", answers), ("others", others)):
                with gzip.open(folder / f"{name}-priceone1-001.jsonl.gz", "wt") as file:
                    file.writelines(json.dumps(line) + "\n" for line in lines)
            if good:
                found = numbers_out.numbers([(RUN, folder)], "b1")
                self.assertEqual([found[f"PRICE_CHANGE_{name}"]["value"] for name in ("MEDIAN", "WAIT", "ROUNDS")], ["4.0 s", "2.0 s", "1"])
            else:
                with self.assertRaises(SystemExit):
                    numbers_out.numbers([(RUN, folder)], "b1")

    def test_a_run_with_a_missing_folder_is_refused(self):
        jobs = ["tests", "trials (one, 32, 1, one1)", "trials (one, 32, 2, one2)"]
        with self.assertRaises(SystemExit):
            numbers_out.whole_run("1", jobs, [Path("trials-one1")])
        numbers_out.whole_run("1", jobs, [Path("trials-one1"), Path("trials-one2")])


if __name__ == "__main__":
    unittest.main()
