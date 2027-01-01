"""The engine, which kills itself at one stage of its work, as a power cut would.

KILL_AT names the stage: "Ledger.split after 2" is just after the second split
is on disk, and "Cluster.capture before 1" just before the first save is asked
for. The tests then start the real engine on what is left.
"""

import os
import signal
import sys
import threading

from engine import __main__, cluster, ledger

owner, _, method = os.environ["KILL_AT"].split()[0].partition(".")
when, number = os.environ["KILL_AT"].split()[1:]
kind = {"Ledger": ledger.Ledger, "Cluster": cluster.Cluster}[owner]
real, calls, one_at_a_time = getattr(kind, method), [], threading.Lock()


def stop() -> None:
    os.kill(os.getpid(), signal.SIGKILL)


def deadly(*words: object, **more: object) -> object:
    with one_at_a_time:
        calls.append(1)
        last = len(calls) == int(number)
    if last and when == "before":
        stop()
    result = real(*words, **more)
    if last:
        stop()
    return result


setattr(kind, method, deadly)

if __name__ == "__main__":
    sys.exit(__main__.main())
