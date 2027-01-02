"""A data set that contradicts itself is refused, and the published ones are sound."""

import json
import tempfile
import unittest
from fractions import Fraction
from pathlib import Path

from ibm import record

from .data import made_up


class Folder(unittest.TestCase):
    def setUp(self) -> None:
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        self.folder = Path(holder.name) / "data"


class Original(Folder):
    def refused(self, change, words: str, source: str = record.SIMULATED) -> None:
        """Changes sound data, and expects that it is refused with these words and not written."""
        data = made_up(source)
        self.assertEqual(record.problems(data), [])
        change(data)
        with self.assertRaisesRegex(record.DataError, words):
            record.save(data, self.folder)
        self.assertFalse(self.folder.exists())

    def test_simulated_data_cannot_be_relabelled_physical(self) -> None:
        self.refused(lambda d: d.update(source="physical"), "cannot come from")
        self.refused(lambda d: d.update(source="physical", provider=record.PROVIDERS["physical"]),
                     "is a simulator.*has no job.*used no time")

    def test_physical_data_needs_a_job_a_processor_and_used_time(self) -> None:
        for change, words in (
                (lambda d: d["job"].update(reference=None), "no job"),
                (lambda d: d["job"].update(reference="d5abc"), "no job"),
                (lambda d: d["job"].update(quantum_seconds=0), "no time"),
                (lambda d: d["backend"].update(name="mock_test"), "simulator")):
            with self.subTest(words=words):
                self.refused(change, words, record.PHYSICAL)

    def test_physical_data_is_not_called_simulated(self) -> None:
        self.refused(lambda d: d.update(source="simulated"), "looks like a real computer", record.PHYSICAL)
        self.refused(lambda d: d.update(source="measured"), "not physical or simulated")

    def test_lost_and_changed_outcomes_are_found(self) -> None:
        bell = lambda d: d["circuits"][0]  # noqa: E731
        self.refused(lambda d: bell(d)["counts"].pop("10"), "add to 7")
        self.refused(lambda d: bell(d)["counts"].update({"10": 2, "01": 0}), "not those of the shots")
        self.refused(lambda d: bell(d).update(shots_in_order="00 11"), "2 shots in order")
        self.refused(lambda d: bell(d).update(
            counts={"000": 8}, shots_in_order=" ".join(["000"] * 8)), "does not have 2 bits")
        self.refused(lambda d: d["circuits"].pop(), "the circuits are")
        self.refused(lambda d: bell(d).update(qasm="x q[0];"), "not the circuit")
        self.refused(lambda d: d.pop("shots"), "missing")

    def test_bits_the_other_way_round_are_found(self) -> None:
        def turn(data: dict) -> None:
            for circuit in data["circuits"]:
                circuit["counts"] = {bits[::-1]: n for bits, n in circuit["counts"].items()}
                circuit["shots_in_order"] = circuit["shots_in_order"][::-1]
        self.refused(turn, "reverse order")
        self.refused(lambda d: d.update(bit_order=record.OUR_ORDER), "order of bits")

    def test_accounts_are_not_stored(self) -> None:
        for text in ("crn:v1:bluemix:public:quantum-computing", "someone@example.com", "/Users/someone/x"):
            with self.subTest(text=text):
                self.refused(lambda d: d["options"].update(note=text), "account")


class Normalised(Folder):
    def test_each_outcome_is_traced_to_its_count(self) -> None:
        record.save(made_up(), self.folder)
        data, normal = record.load(self.folder)
        for circuit in normal["circuits"]:
            self.assertEqual(sum(Fraction(o["share"]) for o in circuit["outcomes"]), 1)
            for outcome in circuit["outcomes"]:
                name, _, path = outcome["from"].partition("#/")
                self.assertEqual(name, "original.json")
                found = data
                for part in path.split("/"):
                    found = found[int(part) if isinstance(found, list) else part]
                self.assertEqual(found, outcome["count"])
        self.assertEqual([(o["outcome"], o["count"], o["first_shot"]) for o in normal["circuits"][0]["outcomes"]],
                         [("00", 3, 0), ("11", 3, 1), ("10", 1, 3), ("01", 1, 7)])

    def test_a_change_in_either_file_is_found(self) -> None:
        for name, old, new in (("normalised.json", '"count": 3', '"count": 4'),
                               ("normalised.json", "simulated", "physical"), ("original.json", "fake_test", "fake_best")):
            with self.subTest(name=name, new=new):
                record.save(made_up(), self.folder)
                path = self.folder / name
                path.write_text(path.read_text().replace(old, new, 1))
                with self.assertRaises(record.DataError):
                    record.load(self.folder)

    def test_physical_data_is_never_replaced(self) -> None:
        record.save(made_up(record.PHYSICAL), self.folder)
        with self.assertRaisesRegex(record.DataError, "not replaced"):
            record.save(made_up(), self.folder)

    def test_the_published_data_sets_are_sound(self) -> None:
        folders = [f for f in Path("results").glob("ibm-*") if (f / record.ORIGINAL).exists()]
        self.assertTrue(folders)
        for folder in folders:
            with self.subTest(folder=folder):
                self.assertEqual(f"ibm-{record.load(folder)[0]['source']}", folder.name)
                self.assertLess(sum(len(json.dumps(part)) for part in record.load(folder)), 200_000)


if __name__ == "__main__":
    unittest.main()
