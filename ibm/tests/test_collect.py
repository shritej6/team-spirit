"""The collector. The tests that need IBM's software are skipped without it. None contacts IBM."""

import contextlib
import copy
import importlib.util
import io
import re
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from ibm import collect, record

HAS_QISKIT = importlib.util.find_spec("qiskit_ibm_runtime") is not None


class WithoutQiskit(unittest.TestCase):
    def test_the_estimate_and_its_limit(self) -> None:
        self.assertAlmostEqual(collect.estimate(3, 4096), 3 * 2 + 3 * 4096 * 0.00035)
        collect.check_limit(60, 60)
        with self.assertRaises(collect.Refused):
            collect.check_limit(60.1, 60)

    def test_a_job_above_the_limit_is_refused_before_any_contact(self) -> None:
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(collect, "connect") as connect, \
                mock.patch.object(collect, "WAITING", Path(folder) / "none"), self.assertRaises(collect.Refused):
            collect.send(1_000_000, 60, None, 1, Path(folder))
        connect.assert_not_called()

    def test_messages_hide_keys_accounts_and_jobs(self) -> None:
        text = collect.hide("bad key " + "aB3_" * 11 + " of me@example.com in crn:v1:bluemix:public:x::")
        self.assertEqual(text, "bad key [hidden] of [hidden] in [hidden]")

    def test_only_the_free_plan_with_time_left(self) -> None:
        service = mock.Mock()
        service.active_instance.return_value = "a"
        usage = {"usage_remaining_seconds": 500}
        for plan, left, good in (("open", usage, True), ("pay-as-you-go", usage, False), ("unknown", usage, False),
                                 ("open", {"usage_remaining_seconds": 59}, False),
                                 ("open", {"usage_limit_reached": True}, False)):
            service.instances.return_value = [{"crn": "a", "plan": plan}, {"crn": "b", "plan": "open"}]
            service.usage.return_value = left
            with self.subTest(plan=plan, left=left), contextlib.redirect_stderr(io.StringIO()):
                with contextlib.nullcontext() if good else self.assertRaises(collect.Refused):
                    collect.check_account(service, mock.Mock(_instance=None), 60)
        service.instances.return_value = [{"crn": "a", "plan": "open"}, {"crn": "b", "plan": "premium"}]
        service.usage.return_value = usage
        with self.assertRaises(collect.Refused):  # the time is free, the computer is not
            collect.check_account(service, mock.Mock(_instance="b"), 60)

    def test_only_the_collector_uses_qiskit(self) -> None:
        files = subprocess.run(["git", "ls-files", "-co", "--exclude-standard", "*.py"], capture_output=True, text=True, check=True).stdout.split()
        users = [f for f in files if re.search(r"^\s*(from|import) qiskit", Path(f).read_text(), re.M)]
        self.assertEqual([f for f in users if not f.startswith("ibm/tests/")], ["ibm/collect.py"])


@unittest.skipUnless(HAS_QISKIT, "needs ibm/requirements.txt")
class WithQiskit(unittest.TestCase):
    """IBM's own classes around a false connection.

    The data comes from the simulator, is called ibm_test, and stays in a temporary folder."""

    @classmethod
    def setUpClass(cls) -> None:
        from qiskit_ibm_runtime.fake_provider import FakeFez
        cls.fake = FakeFez()
        cls.local = collect.submit(cls.fake, 64, {"simulator": {"seed_simulator": 1}})[0]
        cls.result = cls.local.result()

    def setUp(self) -> None:
        from qiskit_ibm_runtime import IBMBackend, QiskitRuntimeService, RuntimeJobV2
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        self.out, self.status, self.in_queue = Path(holder.name), "DONE", False
        self.client = mock.Mock()
        self.service = mock.Mock(spec=QiskitRuntimeService)
        self.service.is_local = False
        settings = copy.copy(self.fake.configuration())
        settings.backend_name = "ibm_test"
        self.backend = IBMBackend(settings, self.service, self.client)
        self.backend._target = self.fake.target
        self.job = RuntimeJobV2(self.backend, self.client, "d5secretjob", "executor", self.service)
        self.service._run.return_value = self.service.job.return_value = self.job
        self.service.active_instance.return_value = "a"
        self.service.instances.return_value = [{"crn": "a", "plan": "open"}]
        self.service.usage.return_value = {"usage_remaining_seconds": 600}
        self.service.least_busy.return_value = self.backend
        self.client.backend_properties.return_value = None
        self.client.job_metadata.return_value = {"usage": {"status": "complete", "qpu_charge_time_seconds": 7}}
        for where, name, new in (
                (collect, "WAITING", self.out / "waiting.json"), (collect, "connect", lambda: self.service),
                (RuntimeJobV2, "status", lambda _: self.status), (RuntimeJobV2, "error_message", lambda _: "broke"),
                (RuntimeJobV2, "wait_for_final_state", self.wait), (RuntimeJobV2, "result", lambda _: self.result)):
            patch = mock.patch.object(where, name, new)
            patch.start()
            self.addCleanup(patch.stop)
        quiet = contextlib.redirect_stderr(io.StringIO())
        quiet.__enter__()
        self.addCleanup(quiet.__exit__, None, None, None)

    def wait(self, timeout: float) -> None:
        from qiskit_ibm_runtime.exceptions import RuntimeJobTimeoutError
        if self.in_queue:
            raise RuntimeJobTimeoutError("not yet")

    def send(self):
        return collect.send(64, 60, None, 1, self.out)

    def test_a_simulation_is_called_one(self) -> None:
        folder = collect.simulate(64, self.out)
        data, _ = record.load(folder)
        self.assertEqual((folder.name, data["source"], data["job"]["reference"]), ("ibm-simulated", "simulated", None))

    def test_one_job_from_sending_to_the_data_set(self) -> None:
        folder = self.send()
        self.service._run.assert_called_once()
        self.assertEqual(self.service._run.call_args.kwargs["options"]["max_execution_time"], 60)
        data, _ = record.load(folder)
        self.assertEqual((folder.name, data["source"], data["job"]["quantum_seconds"]), ("ibm-physical", "physical", 7))
        self.assertNotIn("d5secretjob", (folder / record.ORIGINAL).read_text())
        self.assertFalse(collect.WAITING.exists())

    def test_a_job_in_the_queue_is_fetched_later_and_not_sent_twice(self) -> None:
        self.in_queue = True
        self.assertIsNone(self.send())
        self.assertEqual(collect.WAITING.stat().st_mode & 0o777, 0o600)
        with self.assertRaisesRegex(collect.Refused, "already sent"):
            self.send()
        self.in_queue = False
        self.assertEqual(record.load(collect.fetch(1, self.out))[0]["source"], "physical")
        self.service._run.assert_called_once()

    def test_a_failed_job_gives_no_data(self) -> None:
        self.status = "ERROR"
        with self.assertRaisesRegex(collect.Refused, "ended as ERROR"):
            self.send()
        self.assertFalse((self.out / "ibm-physical").exists())

    def test_random_numbers_of_a_dry_run_are_not_physical(self) -> None:
        self.backend._is_mock = True
        self.assertTrue(self.backend.is_mock)
        with self.assertRaisesRegex(collect.Refused, "real quantum computer"):
            self.send()
        self.assertEqual(list(self.out.glob("ibm-*")), [])

    def test_nothing_else_is_physical(self) -> None:
        self.assertEqual(collect.source_of(self.backend, self.job), "physical")
        for backend, job in ((self.fake, self.job), (self.backend, mock.Mock()), (mock.Mock(), self.job),
                             (self.backend, self.local)):
            self.assertEqual(collect.source_of(backend, job), "simulated")

    def test_the_interval_agrees_with_scipy(self) -> None:
        from scipy.stats import binomtest
        from ibm.compare import interval
        for count in (1, 33, 155, 4000):
            theirs = binomtest(count, 4096).proportion_ci(0.95, "exact")
            self.assertAlmostEqual(interval(count, 4096)[0], theirs.low, places=8)
            self.assertAlmostEqual(interval(count, 4096)[1], theirs.high, places=8)

    def test_the_ideal_agrees_with_qiskit(self) -> None:
        from qiskit import qasm2
        from qiskit.quantum_info import Statevector
        from ibm.circuits import CIRCUITS
        from ibm.reference import ideal
        for circuit in CIRCUITS:
            made = qasm2.loads(circuit.qasm).remove_final_measurements(inplace=False)
            theirs = Statevector(made).probabilities_dict(decimals=12)
            self.assertEqual({int(bits, 2): round(p, 9) for bits, p in theirs.items()},
                             {n: round(float(p), 9) for n, p in ideal(circuit.qasm).items()})


if __name__ == "__main__":
    unittest.main()
