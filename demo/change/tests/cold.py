"""A planted fault on real machines: after the change has ended, one machine is stopped by force and
started from its disk, as a machine whose memory was lost. The checks must name it. No part of the
counted trials uses this file.

usage: cold.py FOLDER --place one --all-named --trials 7 [words of trial.py]
Trial 1 is left alone. 2 to 4 commit and 5 to 7 cancel, each with a, b or c started cold.
"""
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import kill  # noqa: E402
import trial  # noqa: E402


def plan(_seed, number, _kinds, never=()):
    return kill.Plan(number, "abort" if number > 4 else "commit", "none")


class Cold(trial.Trial):
    def after_the_end(self, took, length):
        super().after_the_end(took, length)
        if self.plan.number > 1:
            machine = self.machines["abc"[(self.plan.number - 2) % 3]]
            self.place.vx("machine", "stop", machine, "--force", "--wait")
            self.place.vx("machine", "start", machine, "--wait")
            time.sleep(4)      # its program starts, and the customers hear it


if __name__ == "__main__":
    sys.exit(trial.main(made=Cold, planned=plan))
