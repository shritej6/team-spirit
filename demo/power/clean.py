"""The control: a machine that is upgraded, and then stopped and started in the
normal way. It must pass the rules for a power cut. usage: clean.py BASE FILE"""
import json
import sys
from pathlib import Path

import rules
import power


def control(cluster, point, world):
    """Upgrades a copy to its end, syncs its disk, stops and starts it. Returns (passed, words, facts)."""
    machine = cluster.fork(point, world, False)
    try:
        power.answers(machine)
        power.put(machine, "order", {"how": "now", "number": 0})
        power.note(machine, "held")
        boot = power.note(machine, "ready")[0]["boot"]
        power.inside(machine, "sync")
        power.vx("machine", "stop", machine, "--wait")
        power.vx("machine", "start", machine, "--wait")
        power.answers(machine)
        facts = json.loads(power.inside(machine, "python3", "-B", "/opt/power/after.py", "now", patience=power.SOON))
    finally:
        cluster.remove(machine)
    wrong = rules.wrong(facts, boot)
    return not wrong, "; ".join(wrong) or "back in the old state, and the upgrade works again", facts


if __name__ == "__main__":
    CLUSTER = power.Machines("power-clean")
    try:
        POINT = CLUSTER.capture(sys.argv[1], "base")
        ROW = {"how": "clean restart", "number": 0, "step": "after its last step", "age": 0, "fate": "restart",
               **power.verdict("clean", lambda world: control(CLUSTER, POINT, world))}
    finally:
        CLUSTER.clear()
    Path(sys.argv[2]).write_text(json.dumps(ROW) + "\n")
    print(ROW["state"], ROW["words"])
