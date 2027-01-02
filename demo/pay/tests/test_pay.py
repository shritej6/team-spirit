"""Tests of the payment mission without Virtax. The processes are real, and the
device is played from a list of answers. Run: python3 -m unittest discover -s demo/pay/tests"""

import itertools
import os
import socket
import sys
import tempfile
import threading
import time
import unittest
import unittest.mock
from fractions import Fraction
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import models  # noqa: E402
import pay  # noqa: E402

# A device that reads its next answer from a file, which all processes share. A word is
# the fault that happens if this fault is asked about. Any other word: nothing happens.
PLAYED = '''import os
class Qpu:
    def draw(self, what):
        script = os.environ["SCRIPT"]
        with open(script) as file:
            lines = file.read().split()
        with open(script, "w") as file:
            file.write(" ".join(lines[1:]))
        return [0] if lines and lines[0] == what else []
'''


def free_port():
    with socket.create_server(("127.0.0.1", 0)) as found:
        return found.getsockname()[1]


class Paying(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        (self.folder / "qpu.py").write_text(PLAYED)

    def wrong(self, how, *script):
        """What is wrong after these answers of the device, one for each question."""
        home = Path(tempfile.mkdtemp(dir=self.folder))
        (home / "script").write_text(" ".join(script))
        shop = pay.Shop(home, how, free_port())
        with unittest.mock.patch.dict(os.environ, {"PYTHONPATH": str(self.folder), "SCRIPT": str(home / "script")}):
            try:
                return pay.buy(shop, how)
            finally:
                shop.close()

    def test_nothing_goes_wrong(self):
        for how in ("before", "usual", "now"):
            self.assertEqual(self.wrong(how), [])

    def test_a_lost_answer_takes_money_twice_before_the_fix(self):
        for lost in (["no", "no", "answer_lost"], ["no", "killed"]):
            self.assertEqual(self.wrong("before", *lost), ["order 1 was paid 2 times"])
            self.assertEqual(self.wrong("usual", *lost), [])

    def test_three_lost_answers_beat_the_usual_fix(self):
        lost = ["no", "no", "answer_lost"] * 3
        self.assertEqual(self.wrong("usual", *lost), ["order 1 was paid, but the customer was told that it failed"])
        self.assertEqual(self.wrong("now", *lost), [])

    def test_a_request_that_never_arrived_takes_nothing(self):
        self.assertEqual(self.wrong("usual", *["request_lost"] * 3), [])

    def test_a_killed_service_takes_no_more_customers(self):
        """Else the next try is lost in the dying process, and no question was asked about that."""
        sys.path.insert(0, str(self.folder))
        self.addCleanup(sys.path.remove, str(self.folder))
        import shop
        script, port, open_when_killed = self.folder / "script", free_port(), []
        script.write_text("no killed")

        def killed(*_):
            with socket.socket() as customer:
                open_when_killed.append(customer.connect_ex(("127.0.0.1", port)) == 0)
            raise SystemExit

        with unittest.mock.patch.dict(os.environ, {"SCRIPT": str(script)}), \
                unittest.mock.patch.object(shop.os, "kill", killed):
            service = threading.Thread(target=shop.serve, args=(port, self.folder / "shop.db", "usual"), daemon=True)
            service.start()
            self.order(port)
            service.join(10)
        self.assertEqual(open_when_killed, [False])

    def order(self, port):
        """Pays once, and waits until the service is there."""
        until = time.monotonic() + 10
        while True:
            try:
                with socket.create_connection(("127.0.0.1", port)) as line:
                    line.sendall(b"order 1")
                    return line.recv(100)
            except ConnectionRefusedError:
                if time.monotonic() > until:
                    raise
                time.sleep(0.01)


class Exact(unittest.TestCase):
    def test_it_agrees_with_every_way_written_out(self):
        good = (1 - models.LOST) * (1 - models.KILLED) * (1 - models.LOST)
        ways = {"answered": good, "lost": models.LOST, "taken": 1 - models.LOST - good}
        for how in ("before", "usual", "now"):
            fails = Fraction(0)
            for row in itertools.product(ways, repeat=models.TRIES):
                chance = ways[row[0]] * ways[row[1]] * ways[row[2]]
                used = row[:row.index("answered") + 1] if "answered" in row else row
                count = sum(way != "lost" for way in used)
                taken = count if how == "before" else min(count, 1)
                told = "paid" if "answered" in row else "not known yet" if how == "now" else "failed"
                fails += chance * bool(pay.problem("x", told, taken))
            self.assertEqual(models.order_fails(how), fails, how)


if __name__ == "__main__":
    unittest.main()
