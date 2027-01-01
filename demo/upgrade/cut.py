"""A planted fault: an upgrade that ends one worker process of nginx, and every
connection that it holds. The mission must see it. usage: cut.py apply --pid PID
"""
import os
import signal
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(path) for path in (HERE.parent / "shield", HERE.parents[1] / "shield")]
from nginx import Server  # noqa: E402

NOTE = Path("/var/lib/upgrade-cut")
NOTE.write_text("begun")
os.kill(Server(int(sys.argv[3])).processes()[1], signal.SIGKILL)
NOTE.write_text("done")
