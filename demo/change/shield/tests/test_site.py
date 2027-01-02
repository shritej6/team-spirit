"""The whole test with two real nginx on plain Linux, in network namespaces (tests/vx). Shows
that the script leaves a mix, that `vx change` as we use it leaves none, and that a planted
fault in it is found. Takes about a minute. Needs root, nginx-light with OpenSSL 3.0,
shield/build, a Python with OpenSSL 3.5, and for `change` the practice command fake_vx.py."""
import json
import os
import shutil
import ssl
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
SITE = [word for last in (1, 2, 4) for word in ("--site", f"10.99.7.{last}:443")]
FAKE = Path(os.environ.get("FAKE_VX", ROOT / "demo/change/fake_vx.py"))
READY = sys.platform == "linux" and os.geteuid() == 0 and ssl.OPENSSL_VERSION_INFO >= (3, 5) and \
    shutil.which("nginx") and (ROOT / "shield/build/agent.so").exists()


@unittest.skipUnless(READY, "needs Linux, root, nginx, shield/build and OpenSSL 3.5 in Python")
class TwoMachines(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.addClassCleanup(subprocess.run, [HERE / "vx", "down"], check=True)
        subprocess.run([HERE / "vx", "up"], check=True)
        time.sleep(1.5)

    def trials(self, way, number, plant=""):
        """The exit code of trials.py, and its lines."""
        with tempfile.TemporaryDirectory() as folder:
            done = subprocess.run(
                [sys.executable, "-B", HERE.parent / "trials.py", way, folder, "--a", "a", "--b", "b", "--client", "client",
                 *SITE, "--trials", str(number)], capture_output=True, text=True,
                env={**os.environ, "PATH": f"{HERE}:{os.environ['PATH']}", "CHANGE_PLANT": plant})
            return done.returncode, [json.loads(line) for line in Path(folder, "trials.jsonl").read_text().splitlines()]

    def test_a_script_that_is_killed_leaves_a_mix(self):
        code, (whole, between) = self.trials("script", 2)
        self.assertEqual(code, 0, (whole, between))
        self.assertEqual((whole["seen"]["ended"], between["seen"]["ended"]), ("all", "mix"))
        self.assertGreater(between["seen"]["orders_in_a_mix"], 0)

    @unittest.skipUnless(FAKE.exists(), "needs demo/change/fake_vx.py")
    def test_one_change_leaves_none(self):
        code, lines = self.trials("change", 3)
        self.assertEqual(code, 0, lines)
        self.assertEqual([line["seen"]["ended"] for line in lines[:2]], ["all", "none"])

    @unittest.skipUnless(FAKE.exists(), "needs demo/change/fake_vx.py")
    def test_customers_who_are_not_held_see_the_mix(self):
        code, (whole,) = self.trials("change", 1, "no-hold")
        self.assertEqual((code, whole["as_wanted"]), (1, False), whole)

    @unittest.skipUnless(FAKE.exists(), "needs demo/change/fake_vx.py")
    def test_a_copy_that_refuses_cancels_all(self):
        code, (whole,) = self.trials("change", 1, "refuse-b")
        self.assertEqual((code, whole["caller_exit"], whole["state"]), (1, 1, "aborted"), whole)
        self.assertEqual((whole["seen"]["ended"], whole["said_done_ns"]), ("none", None))


if __name__ == "__main__":
    unittest.main()
