"""The older and the fixed upgrade, tried on copies of one running machine.

Customers hold connections to a running nginx and use them. Then this program
asks /dev/qpu0 which future it is in. The machine is saved with that one question
open, and every answer but the first goes to a copy of it: no upgrade, or the
older or the fixed one, killed at one of its steps. Each future first says what
it finds in its machine, and last what is left of that.

The note of a verdict is words, a new line, and JSON.
usage: mission.py PID_FILE BEFORE_STEPS NOW_STEPS all|first|fresh
"""
import importlib.util
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
UPGRADE = HERE.parent / "upgrade"


def _upgrade_mission():
    """demo/upgrade/mission.py. It has the same name as this file, so a plain import
    would find this one."""
    sys.path.insert(0, str(UPGRADE))
    spec = importlib.util.spec_from_file_location("upgrade_mission", UPGRADE / "mission.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


upgrade = _upgrade_mission()
sys.path.insert(0, str(HERE))
import futures  # noqa: E402
from alive import Alive, files_with, lines  # noqa: E402


def control(customers):
    """Nothing is upgraded. (passed, note)"""
    wrong = customers.cut_off()
    if upgrade.chosen(customers.address) == upgrade.NEW:
        wrong.append("quantum-safe, but nothing was upgraded")
    return not wrong, f"no upgrade: {'; '.join(wrong) or 'nobody cut off'}"


def run(one, customers, master, steps):
    """Does what this future is for. (passed, note)"""
    version, number = one["version"], one["kill_at"]
    if version == "none":
        return control(customers)
    return upgrade.future(customers, master, steps[version], number, version)


def left(alive, found, first):
    """What is the same at the end as when this future began."""
    last = alive.look()
    return {"connections_the_same": sum(one == two and None not in one
                                        for one, two in zip(first, alive.connections())),
            "nginx_the_same": sum(one == two for one, two in zip(found["nginx"], last["nginx"])),
            "marker": last["marker"], "writes_in_memory": last["writes_in_memory"],
            "write_on_disk": last["write_on_disk"]}


def main(pid_file, before, now, which):
    """Prepares the machine, asks the one question, and gives the verdict of this future."""
    from qpu import Qpu                   # only in a machine with the device
    steps = {"before": json.loads(Path(before).read_text()), "now": json.loads(Path(now).read_text())}
    planned = futures.futures(steps["before"], steps["now"], which)
    master, already = int(Path(pid_file).read_text()), lines()
    server = upgrade.Server(master)
    customers = upgrade.Customers(server)
    alive = Alive(server, customers, already)
    alive.work()
    saved, qpu = alive.look(), Qpu()

    (number,) = qpu.draw("future")        # the machine is saved and copied here

    found, connections, one = alive.look(), alive.connections(), planned[number]
    mine = f"future {number} wrote this"
    alive.write(mine)
    passed, words = run(one, customers, master, steps)
    facts = {"future": number, **one, "found": found,
             "changed_since_the_save": [name for name in saved if saved[name] != found[name]],
             "left": left(alive, found, connections)}
    if one["version"] == "none":
        facts["files_with_marker"] = files_with(alive.marker)
        facts["files_with_own_write"] = files_with(mine)   # the search does find things
    qpu.verdict(passed, f"{words}\n{json.dumps(facts)}")


if __name__ == "__main__":
    main(*sys.argv[1:])
