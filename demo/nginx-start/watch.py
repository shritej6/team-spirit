"""Writes what this whole host uses, four times a second, until it is ended.
Memory is what Linux could not give to a new program without swapping: total
less available. The pool is the blocks on disk of the file that holds Virtax's
disks and saved machines. usage: watch.py FILE [POOL_FILE]
"""
import json
import os
import sys
import time
from pathlib import Path

EVERY = 0.25
TICKS = os.sysconf("SC_CLK_TCK")


def memory():
    rows = (line.split() for line in Path("/proc/meminfo").read_text().splitlines())
    size = {row[0].rstrip(":"): int(row[1]) * 1024 for row in rows}
    return {"memory": size["MemTotal"] - size["MemAvailable"], "shared": size["Shmem"],
            "cached": size["Cached"], "total": size["MemTotal"]}


def processor():
    """Seconds of work since the start of the host, as scripts/cpu-seconds.sh counts."""
    spent = [int(word) for word in Path("/proc/stat").read_text().split("\n")[0].split()[1:]]
    return sum(spent[i] for i in (0, 1, 2, 5, 6, 7)) / TICKS


def sample(pool):
    disk = os.statvfs("/")
    return {"at": time.time(), **memory(), "processor": processor(),
            "disk": (disk.f_blocks - disk.f_bfree) * disk.f_frsize,
            "pool": os.stat(pool).st_blocks * 512 if pool else 0}


def main(file, pool=None):
    with open(file, "w", encoding="utf-8") as out:
        while True:
            print(json.dumps(sample(pool)), file=out, flush=True)
            time.sleep(EVERY)


if __name__ == "__main__":
    main(*sys.argv[1:])
