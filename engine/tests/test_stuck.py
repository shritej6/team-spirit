"""A machine that cannot be removed costs no result, and the engine names it.

FAKE_STUCK=N makes the first N copies stay for ever. hasty.py is the engine with short
waits. Such a machine still runs, so the exit code is 1 although the result is whole.
"""

import json
import unittest

from engine.tests.test_explore import SILENT_IF_ONCE, Run


class Stuck(unittest.TestCase):
    def begin(self, program: str, stuck: int) -> Run:
        run = Run(program)
        run.module = "engine.tests.hasty"
        run.environment["FAKE_STUCK"] = str(stuck)
        self.addCleanup(run.close)
        return run

    def ended(self, run: Run, *more: str) -> tuple[int, str, str]:
        """The engine's exit code, its output and its log."""
        engine = run.engine(*more)
        out, said = engine.communicate(timeout=60)
        return engine.returncode, out, said

    def stuck(self, run: Run) -> list[str]:
        """The machines that stayed."""
        return [machine["id"] for machine in run.left()["machine"] if machine.get("stuck")]

    def test_the_whole_result_is_said_and_the_machine_is_named(self) -> None:
        run = self.begin("noisy", 1)
        code, out, said = self.ended(run)
        (machine,) = self.stuck(run)
        result = json.loads(out)
        self.assertEqual((result["unknown"], result["stopped"]["reason"]), ("0", "all explored"))
        self.assertIn(machine, result["stopped"]["why"])
        self.assertEqual(code, 1, said)  # something of the run still runs
        self.assertIn(machine, said.splitlines()[-1])
        self.assertIn(f"still holds {run.left()['disk'][0]['id']}", said)
        # All else of the run is gone; its disk cannot be, while it is there.
        self.assertEqual([len(run.left()[kind]) for kind in ("machine", "point", "disk")], [1, 0, 1])

    def test_the_result_is_the_one_without_it(self) -> None:
        usual = self.begin("noisy", 0).finish()
        _, out, _ = self.ended(self.begin("noisy", 1))
        for what in ("passed", "failed", "unknown"):
            self.assertEqual(json.loads(out)[what], usual[what])

    def test_a_run_that_stopped_early_goes_on_beside_it(self) -> None:
        run = self.begin("noisy", 1)
        self.ended(run, "--worlds", "3")
        _, out, said = self.ended(run)
        self.assertEqual(json.loads(out)["unknown"], "0", said)

    def test_a_silent_world_that_stays_is_not_started_beside_itself(self) -> None:
        run = self.begin("mute", 1)
        _, out, _ = self.ended(run, *SILENT_IF_ONCE)
        self.assertEqual(json.loads(out)["stopped"]["reason"], "no result from some")
        self.assertEqual(json.loads(out)["worlds"], {"passed": 1, "silent": 1, "split": 1})
        # A world that started again would have a second machine under the same name.
        names = [machine["name"] for machine in run.left()["machine"]]
        self.assertEqual(len(names), len(set(names)))

    def test_more_than_run_at_once_stop_the_run(self) -> None:
        run = self.begin("noisy", 1000)
        code, _, said = self.ended(run, "--parallel", "2")
        self.assertEqual(code, 1)
        result = run.report()
        self.assertEqual(result["stopped"]["reason"], "infrastructure failed", said)
        self.assertNotEqual(result["unknown"], "0")  # it did not go on to the end


if __name__ == "__main__":
    unittest.main()
