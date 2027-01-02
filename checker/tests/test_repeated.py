"""The published repeats of the killed upgrade without Virtax, compared with the records of the Virtax machines."""
import json
import re
import unittest
from collections import defaultdict
from pathlib import Path

RESULTS = Path(__file__).resolve().parents[2] / "results"
# What may change from run to run: a process number, which worker held how many connections.
CHANCE = ((r"process \d+", "process N"), (r"\d+ of 20 old", "N of 20 old"))
# What the mission says since the recorded run, and did not say then.
ADDED = r"; nginx's main process is dead.*| \(old connections: .*\)$"


def lines(name):
    return [json.loads(line) for line in (RESULTS / name).read_text().splitlines()]


def reason(note):
    """What a note says, without the parts that may differ from run to run."""
    note = re.sub(ADDED, "", note)
    for found, word in CHANCE:
        note = re.sub(found, word, note)
    return note


class Repeated(unittest.TestCase):
    def test_every_future_ended_as_in_its_virtax_machine_three_times(self):
        for how, futures, failed in (("before", 95, 33), ("now", 53, 0)):
            with self.subTest(how):
                runs = defaultdict(list)
                for run in lines(f"upgrade-repeated-{how}.jsonl"):
                    runs[run["answer"]].append((run["state"], reason(run["note"])))
                recorded = {one["answer"]: (one["state"], reason(one["note"]))
                            for one in lines(f"evidence/upgrade-{how}/records.jsonl") if one["answer"]}
                self.assertEqual(runs, {answer: [end] * 3 for answer, end in recorded.items()})
                self.assertEqual((len(runs), sum(state == "failed" for state, _ in recorded.values())), (futures, failed))

    def test_eleven_times_pages_come_without_a_main_process(self):
        dead = {run["answer"] for run in lines("upgrade-repeated-before.jsonl")
                if "main process is dead, and its workers still serve pages" in run["note"]}
        self.assertEqual(len(dead), 11)


if __name__ == "__main__":
    unittest.main()
