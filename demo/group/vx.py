#!/usr/bin/env python3
"""Stands in for `vx`, Virtax's command. Notes when each save and start of a machine
began and ended, and can plant faults: late saves, and calls that fail. Every other
call goes to the real command unchanged.

GROUP_VX     the real command, `vx` unless given
GROUP_CALLS  the file that gets a line of JSON for each save and start
GROUP_APART  seconds: of three saves the second waits this long, the third twice
             as long, so that the machines are saved one after the other
GROUP_FAIL   "capture 5" has every fifth save fail, "create 7" every seventh start,
             "capture 5,create 7" both
"""

import fcntl
import json
import os
import subprocess
import sys
import time


def number_of(word):
    """How many calls of this kind there were before this one. Each call adds one
    byte to a file, under a lock: calls run at the same time."""
    with open(f"{os.environ['GROUP_CALLS']}.{word}", "a+") as calls:
        fcntl.flock(calls, fcntl.LOCK_EX)
        calls.write(".")
        calls.flush()
        return calls.tell() - 1


def planted(word, number):
    """Waits if it is told to; whether this call is to fail."""
    if word == "capture":
        time.sleep(float(os.environ.get("GROUP_APART", 0)) * (number % 3))
    faults = dict(fault.split() for fault in os.environ.get("GROUP_FAIL", "").split(",") if fault)
    return word in faults and number % int(faults[word]) == int(faults[word]) - 1


def main():
    """Makes the call, notes it, and ends with its output and exit code."""
    words = [os.environ.get("GROUP_VX", "vx"), *sys.argv[1:]]
    word = words[2] if words[1] == "machine" and words[2] in ("capture", "create") else None
    if word is None:
        os.execvp(words[0], words)
    fails = planted(word, number_of(word))
    began = time.time()
    done = None if fails else subprocess.run(words, capture_output=True, text=True, check=False)
    made = json.loads(done.stdout)["id"] if done and not done.returncode else None
    note = {"call": word, "of": words[3] if word == "capture" else words[words.index("--point") + 1],
            "made": made, "began": began, "ended": time.time(), "planted": fails}
    with open(os.environ["GROUP_CALLS"], "a") as calls:
        calls.write(json.dumps(note) + "\n")
    if fails:
        sys.exit("a planted fault: this call was never made")
    sys.stdout.write(done.stdout)
    sys.stderr.write(done.stderr)
    sys.exit(done.returncode)


if __name__ == "__main__":
    main()
