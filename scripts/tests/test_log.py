"""The log of a failed job keeps what matters, however much routine comes after it."""

import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "virtax-log.sh"
ROUTINE = "Jan 01 host virtax-worker[1]: 2027-01-01T17:24:31Z  INFO virtax_storage::orders: ordered"
ENDED = "Jan 01 host virtax-worker[1]: 2027-01-01T17:23:49Z  INFO virtax_worker::work: the machine has stopped"


class Log(unittest.TestCase):
    def said(self, *lines: str) -> list[str]:
        with tempfile.NamedTemporaryFile("w", suffix=".log") as log:
            log.write("".join(f"{line}\n" for line in lines))
            log.flush()
            return subprocess.run([SCRIPT, log.name], capture_output=True, text=True, check=True).stdout.splitlines()

    def test_the_end_of_a_machine_is_found_before_much_routine(self) -> None:
        self.assertEqual(self.said(ENDED, *[ROUTINE] * 5000).count(ENDED), 1)

    def test_a_routine_part_that_warns_is_kept(self) -> None:
        warns = ROUTINE.replace(" INFO ", " WARN ")
        self.assertIn(warns, self.said(warns, *[ROUTINE] * 100))

    def test_only_routine_is_no_error(self) -> None:
        self.assertEqual(self.said(*[ROUTINE] * 3).count(ROUTINE), 3)


if __name__ == "__main__":
    unittest.main()
