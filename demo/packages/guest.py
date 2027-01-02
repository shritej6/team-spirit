"""Runs in the machine: customers of nginx, and a package update that is held.

The machine is saved first while this program waits for its order. So each update
begins in a copy of the same machine, and runs from its beginning to the step. All
notes are in /run/power, which is memory: the disk does not change for them.

usage: guest.py wait
ORDER is {"how": HOW, "number": N}: hold at the N-th step of the note `points`; or
0: do not hold. HOW is apt, the update; module, a part of nginx that is added; the
same with dpkg's setting of the container image: unsafe, module-unsafe; or a planted
fault of planted.py. Held, it waits for the note `fate`: kill, or end.
"""
import os
import secrets
import subprocess
import sys
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "power"), str(HERE.parent / "live")]
import disk_steps  # noqa: E402
import inside  # noqa: E402
import owner  # noqa: E402
import planted  # noqa: E402
import states  # noqa: E402
from inside import mission  # noqa: E402

SAID = inside.NOTES / "said"


def told(name):
    """{package: version} from a list that setup.sh made of the downloaded packages.
    "ii" is how dpkg marks a package that is wanted and installed."""
    lines = Path("/opt/packages", name).read_text().splitlines()
    return {package: f"{version} ii" for package, version in map(str.split, lines)}


def command(how):
    """The command of this change: a planted fault, or what the owner asks apt for."""
    return mission.python(HERE / "planted.py", how) if how in planted.TARGETS else list(owner.command(how))


def hold():
    """Tells the host that the step is reached, waits for the fate, and kills or goes on."""
    inside.tell("held", inside.uptime())
    if inside.wait_for("fate") == "kill":
        disk_steps.kill_followed()


def change(how, point):
    """The change, to its end or until it is killed. (its steps, its exit code)"""
    owner.use_setting(how)
    with open(SAID, "w", encoding="utf-8") as said:
        try:
            return disk_steps.follow(command(how), point, hold, stdin=subprocess.DEVNULL, stdout=said, stderr=said,
                                     env={**os.environ, "DEBIAN_FRONTEND": "noninteractive", "LC_ALL": "C"})
        except disk_steps.Killed:
            return None, "killed"


def old_customer(one):
    """What one customer from before sees. An nginx that is replaced closes connections that
    are idle. That is how HTTP works: the customer's program connects again. Lost is who
    then gets nothing."""
    client, port = one
    came = mission.ask(client, owner.after.page_expected(), port)
    if came != mission.CUT:
        return came
    return {mission.GOOD: "good, connected again"}.get(mission.ask_new(owner.ADDRESS, owner.after.page_expected()), mission.CUT)


def seen_by_customers(customers, download):
    """First who was there before, then new ones, then the end of a download."""
    old = dict(mission.together(old_customer, zip(customers.old, customers.ports)))
    return {"old": old, **owner.running(), "download": download.finish()}


def wait():
    """The life of one copy: connect the customers, wait for the order, make the change, look
    at what is there, repair it as an owner would, and leave all facts as the note `result`.
    Raises SystemExit if the change never came to its step: then there is no verdict."""
    customers = mission.Customers(mission.Server(int(inside.PID_FILE.read_text())))
    customers.ask_before()
    download = states.Download()
    download.little()
    me = {"marker": secrets.token_hex(8), "boot": inside.boot_id(), "customers": len(customers.old), "before": owner.packages(),
          "newest": told("newest"), "module": told("module")}
    inside.tell("ready", me)
    order = inside.wait_for("order")
    point = inside.json.loads((inside.NOTES / "points").read_text())[order["number"] - 1] if order["number"] else None
    steps, code = change(order["how"], point)
    if point and not (inside.NOTES / "held").exists():
        raise SystemExit(f"the change ended with {code} and never came to {point}")
    facts = {"boot": me["boot"], "ended": code, "steps": None if steps is None else len(steps),
             "said": SAID.read_text(errors="replace")[-1500:]}
    if order.get("only_steps"):
        return inside.tell("result", {**facts, "names": steps})
    facts |= {"customers": seen_by_customers(customers, download), "found": owner.packages(), "start": owner.start_again()}
    facts |= {**owner.all_commands(order["how"]), "boot_now": inside.boot_id()}
    return inside.tell("result", facts)


if __name__ == "__main__":
    try:
        wait()
    except BaseException:                 # the host must hear of it: no verdict
        inside.tell("broken", traceback.format_exc()[-1500:])
        raise
