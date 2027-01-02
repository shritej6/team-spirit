"""Tests scripts/virtax-log.sh, which shortens the log of Virtax after a job has failed.

The line that matters, such as the end of a machine, must still be there when thousands
of routine lines come after it.
"""

import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "virtax-log.sh"
ROUTINE = "Jan 01 host virtax-worker[1]: 2027-01-01T17:24:31Z  INFO virtax_storage::orders: ordered"
ENDED = "Jan 01 host virtax-worker[1]: 2027-01-01T17:23:49Z  INFO virtax_worker::work: the machine has stopped"


class Log(unittest.TestCase):
    def said(self, *lines: str) -> list[str]:
        """What the script prints of a log with these lines."""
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
        # `grep` ends with 1 when it finds no line, and that must not end the script.
        self.assertEqual(self.said(*[ROUTINE] * 3).count(ROUTINE), 3)


if __name__ == "__main__":
    unittest.main()
