"""Why an exploration stopped: the engine says it, and keeps it in the ledger.

A run that stopped early must say how much is unknown. It must never look like a run
in which all passed. There is one test for each reason in `engine.limits.Stop`, but
for a fault of the engine itself.
"""

import signal
import time
import unittest
from fractions import Fraction

from engine.tests.test_explore import SILENT_IF_ONCE, Run

# For `noisy`, with four errors of 1/10: the chance of no error, and of
# one given error and no other.
NONE, ONE = Fraction(9, 10) ** 4, Fraction(1, 10) * Fraction(9, 10) ** 3


class Ends(unittest.TestCase):
    def begin(self, *programs: str, **environment: str) -> Run:
        run = Run(*programs)
        run.environment |= environment
        self.addCleanup(run.close)
        return run

    def early(self, reason: str, result: dict) -> None:
        """The run stopped for this reason, something is unknown, and F + P + U is 1."""
        self.assertEqual(result["stopped"]["reason"], reason)
        self.assertGreater(Fraction(result["unknown"]), 0)
        self.assertIn("of the chance is unknown", result["stopped"]["why"])
        self.assertEqual(Fraction(result["failed"]) + Fraction(result["passed"])
                         + Fraction(result["unknown"]), 1)

    def test_all_explored(self) -> None:
        result = self.begin("noisy").finish()
        self.assertEqual(result["stopped"], {"reason": "all explored", "why": "nothing is unknown"})

    def test_a_limit_on_futures(self) -> None:
        self.early("futures used up", self.begin("noisy").finish("--worlds", "3"))

    def test_a_range_that_is_narrow_enough(self) -> None:
        self.early("narrow enough", self.begin("noisy").finish("--unknown", "1/10"))

    def test_more_failures_than_allowed(self) -> None:
        run = self.begin("noisy")
        result = run.finish("--most-failed", "0", "--parallel", "1")
        self.early("too many failures", result)
        self.assertEqual(Fraction(result["failed"]), ONE / 9)  # two errors: the first failure, and no more
        self.assertEqual(Fraction(result["passed"]), NONE + 4 * ONE)
        # Without the limit it goes on from there to the whole answer.
        self.assertEqual(run.finish()["stopped"]["reason"], "all explored")

    def test_failures_within_what_is_allowed_do_not_stop_it(self) -> None:
        result = self.begin("uneven").finish("--most-failed", "1/6")  # its exact rate
        self.assertEqual((result["failed"], result["stopped"]["reason"]), ("1/6", "all explored"))

    def test_time_used_up(self) -> None:
        run = self.begin("noisy")
        self.early("time used up", run.finish("--seconds", "0"))
        self.assertEqual(run.finish()["stopped"]["reason"], "all explored")

    def test_futures_that_gave_no_result(self) -> None:
        result = self.begin("mute").finish(*SILENT_IF_ONCE)
        self.early("no result from some", result)

    def test_a_person_who_stops_it(self) -> None:
        # A shell starts a job with & so that it ignores Ctrl-C, and a child would too.
        before = signal.signal(signal.SIGINT, signal.default_int_handler)
        self.addCleanup(signal.signal, signal.SIGINT, before)
        run = self.begin("mute")
        engine = run.engine()
        until = time.monotonic() + 30
        while not run.has("root:1"):
            self.assertLess(time.monotonic(), until)
            time.sleep(0.1)
        engine.send_signal(signal.SIGINT)
        _, said = engine.communicate(timeout=60)
        self.assertEqual(engine.returncode, 130, said)
        self.early("stopped by a person", run.report())

    def test_an_infrastructure_that_fails(self) -> None:
        run = self.begin("two_halves", FAKE_DOWN="list")
        _, said = run.engine().communicate(timeout=60)
        self.assertIn("run the same command to go on", said)
        result = run.report()
        self.early("infrastructure failed", result)
        self.assertIn("no way to the cluster", result["stopped"]["why"])

    def test_an_engine_that_was_killed_gave_no_reason(self) -> None:
        run = self.begin("two_halves", KILL_AT="Ledger.split after 1")
        run.module = "engine.tests.killed"
        run.engine().communicate(timeout=60)
        self.assertEqual(run.report()["stopped"], {"reason": None, "why": None})


if __name__ == "__main__":
    unittest.main()
