"""The program in the machines, the second program, the checker and the comparison, on the same data."""

import contextlib
import io
import itertools
import json
import sys
import tempfile
import unittest
from fractions import Fraction
from pathlib import Path

from checker.__main__ import main as check
from ibm import compare, prepare, record, reference
from ibm.circuits import BY_NAME, CIRCUITS
from ibm.decode import judge

from .data import made_up


def worlds(folder: Path) -> list[dict]:
    """What the engine exports when every outcome has run."""
    name = (folder / "circuit.txt").read_text().strip()
    shares = json.loads((folder / "models.json").read_text())["shots"]["one_of"]
    outcomes = (folder / "outcomes.txt").read_text().split()
    return [{"world": "root", "parent": None, "answer": None, "p": "1", "state": "running", "note": ""}] + [
        {"world": f"root:{n}", "parent": "root", "answer": str(n), "p": share,
         "state": "passed" if judge(name, bits)[0] else "failed", "note": ""}
        for n, (share, bits) in enumerate(zip(shares, outcomes, strict=True))]


class Decoders(unittest.TestCase):
    def test_both_readings_agree_on_every_possible_outcome(self) -> None:
        for circuit in CIRCUITS:
            for bits in map("".join, itertools.product("01", repeat=circuit.bits)):
                with self.subTest(circuit=circuit.name, bits=bits):
                    self.assertNotEqual(judge(circuit.name, bits)[0],
                                        reference.wrong(circuit.name, int(bits[::-1], 2)))

    def test_one_lost_copy_is_repaired_and_two_are_not(self) -> None:
        self.assertTrue(judge("repetition", "01110")[0])
        self.assertFalse(judge("repetition", "00111")[0])

    def test_what_is_no_outcome_is_refused(self) -> None:
        for circuit, bits in (("bell", "0"), ("bell", "0a"), ("ghz", "0000"), ("repetition", "111")):
            with self.subTest(bits=bits), self.assertRaises(ValueError):
                judge(circuit, bits)

    def test_a_perfect_computer(self) -> None:
        half = Fraction(1, 2)
        self.assertEqual(reference.ideal(BY_NAME["bell"].qasm), {0: half, 3: half})
        self.assertEqual(reference.ideal(BY_NAME["ghz"].qasm), {0: half, 7: half})
        self.assertEqual(reference.ideal(BY_NAME["repetition"].qasm), {7: 1})
        self.assertEqual(reference.ideal("h q[0];\nh q[0];"), {0: 1})
        with self.assertRaises(ValueError):
            reference.ideal("t q[0];")


class Replayed(unittest.TestCase):
    def setUp(self) -> None:
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        self.data, self.out = Path(holder.name) / "data", Path(holder.name) / "out"
        record.save(made_up(), self.data)
        prepare.prepare(self.data, self.out)

    def checked(self, name: str, records: list[dict]) -> int:
        """The exit code of the checker for these records of one circuit."""
        folder = self.out / name
        (folder / "worlds").write_text("".join(json.dumps(r) + "\n" for r in records))
        with contextlib.redirect_stderr(io.StringIO()), contextlib.redirect_stdout(io.StringIO()):
            return check(["--repeat", "1", "--models", str(folder / "models.json"),
                          "--records", f"shots={folder / 'records.txt'}", str(folder / "worlds"),
                          "--", sys.executable, "-m", "ibm.world", str(folder)])

    def test_the_checker_repeats_every_world(self) -> None:
        for circuit in CIRCUITS:
            with self.subTest(circuit=circuit.name):
                self.assertEqual(self.checked(circuit.name, worlds(self.out / circuit.name)), 0)

    def test_a_changed_verdict_is_found_by_both(self) -> None:
        records = worlds(self.out / "bell")
        shots = reference.read(str(self.data / record.ORIGINAL), "bell")
        self.assertEqual(reference.world_problems("bell", shots, records), [])
        records[1]["state"] = "failed"
        self.assertEqual(self.checked("bell", records), 1)
        self.assertEqual(len(reference.world_problems("bell", shots, records)), 1)

    def test_a_lost_world_and_a_changed_share_are_found(self) -> None:
        shots = reference.read(str(self.data / record.ORIGINAL), "ghz")
        records = worlds(self.out / "ghz")
        self.assertEqual(len(reference.world_problems("ghz", shots, records[:-1])), 2)
        records[1]["p"] = "1/8"
        self.assertEqual(len(reference.world_problems("ghz", shots, records)), 1)

    def test_rates_by_hand(self) -> None:
        for name, failed in (("bell", 2), ("ghz", 1), ("repetition", 2)):
            shots = reference.read(str(self.data / record.ORIGINAL), name)
            self.assertEqual(reference.failure_rate(name, shots), Fraction(failed, 8))

    def test_comparison(self) -> None:
        sha = record.load(self.data)[1]["original"]["sha256"]
        summary = {"source": "simulated", "original_sha256": sha,
                   "circuits": [{"circuit": "bell", "failed": "1/4", "unknown": "0"}]}
        bell = compare.compare([self.data], [summary])["circuits"][0]
        self.assertEqual((bell["ideal"]["failure_rate"], bell["simulated"]["failure_rate"]), ("0", "1/4"))
        self.assertIsNone(bell["recorded"])  # simulated data never stands there
        self.assertTrue(bell["replayed"][0]["equal_to_the_records"])
        for change in ({"original_sha256": "0"}, {"source": "physical"}, {"circuits": [
                {"circuit": "bell", "failed": "1/8", "unknown": "1/8"}]}):
            with self.subTest(change=change):
                replayed = compare.compare([self.data], [summary | change])["circuits"][0]["replayed"]
                self.assertFalse(replayed[0]["equal_to_the_records"])


class Interval(unittest.TestCase):
    def test_edges_have_a_known_formula(self) -> None:
        low, high = compare.interval(0, 4096)
        self.assertEqual(low, 0)
        self.assertAlmostEqual(high, 1 - 0.025 ** (1 / 4096), places=10)
        self.assertAlmostEqual(compare.interval(4096, 4096)[0], 0.025 ** (1 / 4096), places=10)
        self.assertEqual(compare.interval(4096, 4096)[1], 1)

    def test_a_value_from_the_tables(self) -> None:
        self.assertEqual([round(x, 4) for x in compare.interval(1, 10)], [0.0025, 0.4450])


if __name__ == "__main__":
    unittest.main()
