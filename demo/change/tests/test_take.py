"""take.py shows a real run later, so it must tell the truth and no secret."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
TAKE = HERE.parent / "take.py"


class Take(unittest.TestCase):
    def take(self, program):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / "out" / "take.jsonl"
        done = subprocess.run([sys.executable, "-B", TAKE, path, sys.executable, "-u", "-c", program],
                              stdout=subprocess.PIPE, text=True, check=False)
        return done, [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]

    def test_the_output_the_exit_code_and_the_times_are_kept(self):
        done, rows = self.take("import sys, time\nprint('one')\ntime.sleep(0.5)\nprint('two', file=sys.stderr)\nsys.exit(3)")
        self.assertEqual((done.returncode, done.stdout), (3, "one\ntwo\n"))
        self.assertEqual([row.get("line") for row in rows], [None, "one", "two"])
        self.assertGreater(rows[2]["t"] - rows[1]["t"], 0.4)

    def test_ids_and_addresses_get_short_names(self):
        _, rows = self.take("print('$ vx change begin mch_0123456789ab mch_ab0123456789')\n"
                            "print('chg_0123456789ab mch_ab0123456789 10.64.0.5')")
        self.assertEqual([row["line"] for row in rows[1:]], ["$ vx change begin mch-1 mch-2", "chg-1 mch-2 address-1"])


if __name__ == "__main__":
    unittest.main()
