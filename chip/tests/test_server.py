import json
import os
import subprocess
import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path

from chip import dataset
from chip.server import Client, Server, ServerError

from .test_dataset import recording

ROOT = Path(__file__).resolve().parents[2]
FAKE = str(Path(__file__).with_name("fake_server.py"))
REAL = ROOT / "chip/build/bin/decoding_server"
FLIPPED, QUIET = "100000000", "000000001"


def environment(fault: str = "", program: str = FAKE) -> dict[str, str]:
    return {**os.environ, "PYTHONPATH": str(ROOT), "FAKE": fault, "DECODING_SERVER": program}


class Talking(unittest.TestCase):
    def ask(self, fault: str, *shots: str) -> list[int]:
        with tempfile.TemporaryDirectory() as work, unittest.mock.patch.dict(
                os.environ, environment(fault)), Server(FAKE, Path("none"), Path(work) / "log") as server:
            client = Client(server.port, seconds=0.5)
            self.addCleanup(client.close)
            return [client.decode(shot) for shot in shots]

    def test_each_shot_gets_its_own_answer(self) -> None:
        self.assertEqual(self.ask("", FLIPPED, QUIET, FLIPPED), [1, 0, 1])

    def test_a_decoder_that_keeps_the_last_shot_is_noticed(self) -> None:
        self.assertNotEqual(self.ask("no reset", FLIPPED, QUIET), [1, 0])

    def test_no_answer_is_never_taken_for_one(self) -> None:
        for fault in ("crash", "silent", "error", "never ready", "short", "old reply"):
            with self.subTest(fault=fault), self.assertRaises(ServerError):
                self.ask(fault, QUIET)


class Programs(unittest.TestCase):
    """Two shots are decoded rightly, and detector 0 misleads on the third."""

    def setUp(self) -> None:
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        self.folder = recording(Path(holder.name), [1, 0, 1], "100", "101")

    def compare(self, fault: str = "", *options: str) -> tuple[int, dict]:
        done = subprocess.run([sys.executable, "-m", "chip.compare", *options, str(self.folder)],
                              cwd=ROOT, env=environment(fault), capture_output=True, text=True)
        return done.returncode, json.loads(done.stdout)["recordings"][0] if done.stdout else {}

    def test_agreement_with_the_published_answers(self) -> None:
        code, found = self.compare()
        self.assertEqual((code, found["differ"], found["wrong_nvidia_server"], found["wrong_published"]),
                         (0, 0, 1, 1))

    def test_a_decoder_that_is_wrong_is_reported(self) -> None:
        code, found = self.compare("wrong")
        self.assertEqual((code, found["differ"]), (1, 3))

    def test_too_much_memory_stops_the_run(self) -> None:
        self.assertEqual(self.compare("", "--limit", "1"), (2, {}))

    def test_a_server_that_does_not_start_stops_the_run(self) -> None:
        self.assertEqual(self.compare("crash"), (2, {}))

    def verdict(self, outcome: int, fault: str = "") -> str:
        dataset.prepare(self.folder, self.folder / "out", "shots")
        done = subprocess.run([sys.executable, "-m", "chip.world", str(self.folder / "out")],
                              cwd=ROOT, env=environment(fault), capture_output=True, text=True,
                              input=json.dumps({"outcome": outcome}) + "\n")
        said = [json.loads(line) for line in done.stdout.splitlines()]
        return said[-1].get("result", "none") if said else "none"

    def test_a_world_passes_when_the_decoder_is_right(self) -> None:
        self.assertEqual([self.verdict(n) for n in range(3)], ["pass", "pass", "fail"])

    def test_a_world_without_an_answer_gives_no_verdict(self) -> None:
        self.assertEqual(self.verdict(0, "error"), "none")


@unittest.skipUnless(REAL.exists(), "scripts/build-decoder.sh has not run")
class Real(unittest.TestCase):
    def test_nvidias_server_uses_the_chances_of_the_model(self) -> None:
        """Detector 0 alone means a flip when that error is the likelier one."""
        for flip, other, right in ((0.2, 0.01, 1), (0.01, 0.2, 0)):
            edges = dataset.edges(f"error({flip}) D0 L0\nerror({other}) D0 D1\nerror({other}) D1")
            with self.subTest(right=right), tempfile.TemporaryDirectory() as work:
                config = Path(work) / "config.yaml"
                config.write_text(dataset.server_config(edges, 2))
                with Server(str(REAL), config, Path(work) / "log") as server:
                    client = Client(server.port)
                    self.assertEqual([client.decode(s) for s in ("10", "00", "10")], [right, 0, right])
                    client.close()
