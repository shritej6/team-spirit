"""Planted faults, each of which the judge must find: a file is written in place,
in two halves, with no sync, as torn.py of demo/power does. Runs in the machine, in
the place of the update. usage: planted.py WHAT
  config  nginx's settings: a server that runs on, and does not start again
  page    what customers get
  status  dpkg's own list of packages: no repair works any more
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "power"))
import torn  # noqa: E402

TARGETS = {"config": torn.TARGETS["config"], "page": torn.TARGETS["page"], "status": Path("/var/lib/dpkg/status")}

if __name__ == "__main__":
    torn.rewrite(TARGETS[sys.argv[1]])
