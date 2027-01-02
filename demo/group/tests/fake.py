#!/usr/bin/env python3
"""The engine's simulated cluster, with the machines of demo/group in it. Tests use
it in place of Virtax. As a command it stands in for `vx`. `fake.py guest FOLDER
MACHINE` is one machine: a process whose whole memory is one file, which a save copies.
"""

import json
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve()
ROOT = HERE.parents[3]
sys.path[:0] = [str(ROOT), str(HERE.parents[1])]


def boot(machine):
    """Starts a simulated machine, and returns its process number."""
    from engine.tests import fake_vx
    return subprocess.Popen(
        [sys.executable, HERE, "guest", fake_vx.FOLDER, machine], start_new_session=True,
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).pid


def guest(folder, machine):
    """Runs a Member from its file. It writes the file anew after each answer, so a copy
    of the file goes on from the last answer."""
    from engine.tests.guest import ask
    from group import Member
    memory = Path(folder) / f"{machine}.json"
    saved = json.loads(memory.read_text())
    member, heard = Member(saved["program"], saved.get("state")), saved.get("heard", 0)

    def remember():
        memory.with_suffix(".new").write_text(json.dumps(
            {"program": saved["program"], "state": member.state, "heard": heard}))
        memory.with_suffix(".new").rename(memory)

    remember()
    while member.question:
        question = dict(member.question)
        time.sleep(question.pop("wait", 0))
        answer = ask(machine, heard, question)
        if question["kind"] == "verdict":
            break
        member.hear(answer)
        heard += 1
        remember()
    time.sleep(3600)


if __name__ == "__main__":
    if sys.argv[1] == "guest":
        guest(*sys.argv[2:])
    else:
        from engine.tests import fake_vx
        fake_vx.boot = boot
        fake_vx.main()
