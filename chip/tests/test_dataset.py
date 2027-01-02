"""Recordings, error models and the server's configuration are read and written rightly, or refused."""

import tempfile
import unittest
from fractions import Fraction
from pathlib import Path

from chip import dataset
from chip.dataset import Edge, Shot

MODEL = """error(0.1) D0 L0
error(0.2) D0 D8 ^ D1
detector(1, 2, 0) D0
logical_observable L0
"""


def recording(folder: Path, events: list[int], flips: str, theirs: str) -> Path:
    """Nine detectors, so that a shot does not fill its two bytes."""
    (folder / "properties.yml").write_text("rounds: 1\ncircuit_detectors: 9\n")
    (folder / "detection_events.b8").write_bytes(b"".join(e.to_bytes(2, "little") for e in events))
    (folder / "obs_flips_actual.01").write_text("\n".join(flips) + "\n")
    (folder / dataset.PUBLISHED).write_text("\n".join(theirs) + "\n")
    (folder / "circuit_detector_error_model.dem").write_text(MODEL)
    return folder


class Recording(unittest.TestCase):
    def setUp(self) -> None:
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        self.folder = Path(holder.name)

    def test_bits_are_read_lowest_first(self) -> None:
        recording(self.folder, [0b1, 0b1_0000_0010], "01", "00")
        self.assertEqual(dataset.shots(self.folder), [Shot("100000000", 0), Shot("010000001", 1)])

    def test_damaged_recordings_are_refused(self) -> None:
        for events, flips in (([1], "01"), ([1, 1, 1], "01"), ([1, 0b10_0000_0000], "01"), ([1, 1], "02")):
            with self.subTest(events=events, flips=flips), self.assertRaises(ValueError):
                dataset.shots(recording(self.folder, events, flips, "00"))

    def test_the_table_has_each_shot_once_in_order_and_is_whole(self) -> None:
        a, b, c = Shot("10", 0), Shot("10", 1), Shot("01", 0)
        self.assertEqual(dataset.table([b, a, b, c]), ([b, a, c], ["1/2", "1/4", "1/4"]))
        shares = dataset.table([a, b, c] * 7 + [c])[1]
        self.assertEqual(sum(map(Fraction, shares)), 1)

    def test_a_shot_is_read_back_from_its_line(self) -> None:
        shot = Shot("0101", 1)
        self.assertEqual(Shot.parse(shot.line + "\n"), shot)
        for line in ("", "01", "01 2", "0a 1", "01 1 1"):
            with self.subTest(line=line), self.assertRaises(ValueError):
                Shot.parse(line)


class Model(unittest.TestCase):
    def test_a_suggested_split_gives_an_edge_for_each_part(self) -> None:
        self.assertEqual(dataset.edges(MODEL), [
            Edge(0.1, (0,), True), Edge(0.2, (0, 8), False), Edge(0.2, (1,), False)])

    def test_what_we_cannot_use_is_refused_not_skipped(self) -> None:
        for line in ("error(0.1) D0 D1 D2", "error(0.1) L0", "error(0.1) D0 L1",
                     "error(0.1) D0 D0", "repeat 3 {", "shift_detectors 4"):
            with self.subTest(line=line), self.assertRaises(ValueError):
                dataset.edges(line)

    def test_the_config_holds_the_model_by_detector(self) -> None:
        text = dataset.server_config(dataset.edges(MODEL), 9)
        self.assertIn("H_sparse: [0, 1, -1, 2, -1, -1, -1, -1, -1, -1, -1, 1, -1]", text)
        self.assertIn("O_sparse: [0, -1]", text)
        self.assertIn("error_rate_vec: [0.1, 0.2, 0.2]", text)
