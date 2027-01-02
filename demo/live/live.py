"""Rehearses a risky change on the server that runs now, and then carries it out.

1. A live nginx, with customers in its machine and in another one.
2. It is saved once, while they work. From that point the whole kill test runs in
   copies that reach nothing. The live machine goes on.
3. Only if no copy fails, and the live machine is still as it was saved, the
   upgrade is applied to it. Its customers must not notice.
Then the same test runs the other way: on an nginx started from the same disk.

Runs on the host. usage: live.py STATE FOLDER --disk ID [--how cut] [--then reload|worker]
Leaves STATE.json, and one record for each future in STATE-live.worlds and
STATE-fresh.worlds. Exit code 0: the experiment worked, whatever came out.
"""
import argparse
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import rules  # noqa: E402
from lab import RUN, Failed, Lab, address_of, explore  # noqa: E402
from nginx import Refused  # noqa: E402

DOOR = 7000
PROGRAM = ("sh", "/opt/live/program.sh")
SHIELD = 'python3 -B /opt/shield/shield.py {} --pid "$(cat /run/nginx.pid)"'
# What can happen to a live machine between its copy and its upgrade, planted here.
THEN = {"reload": "nginx -s reload; sleep 1",
        "worker": 'pkill -9 -o -P "$(cat /run/nginx.pid)"; sleep 1'}


def kill_test(lab, point, has_net, folder, name, door):
    """The upgrade killed before each of its steps, each in a copy of its own. Returns the
    futures, the counted steps, the word of the independent checker, and the seconds."""
    first = lab.copy(point, has_net)      # one whole upgrade: which steps are there?
    first.put("count", "")
    counted = first.wait_for("counted")
    if counted is None:
        raise Failed(f"the steps were not counted: {first.log()}")
    lab.remove(first)
    root = lab.copy(point, has_net)
    for what, facts in (("steps", counted), ("door", door)):
        root.put(what, json.dumps(facts))
    futures = len(counted["steps"]) + 1
    began = time.monotonic()
    checker = explore(root, folder, name, [f"1/{futures}"] * futures)
    found = rules.read((folder / f"{name}.worlds").read_text().splitlines())
    return found, counted, checker, round(time.monotonic() - began, 1)


def tested(lab, machine, has_net, folder, name, door, before=lambda _: None):
    """Saves `machine` once and judges what its copies found. `before` tells the customers
    outside what goes on now. Returns the look from before the save, the point, and the test."""
    look = machine.ask("look")
    # The fresh start uses this disk alone, so it must have all that was written.
    machine.must("sync")
    before("saved")
    began = time.monotonic()
    point = lab.save(machine)
    saved_in = round(time.monotonic() - began, 2)
    time.sleep(0.5)
    before("copies run")
    found, counted, checker, seconds = kill_test(lab, point, has_net, folder, name, door)
    said = rules.kill_test(found, counted, checker, look)
    return look, point, {**said, "counted": {key: counted[key] for key in ("code", "reply", "wrong")},
                         "seconds": seconds, "save_call_seconds": saved_in}


def outside_machine(lab, disk, net):
    """The machine for the customers outside. It waits until they are started."""
    outside = lab.start(disk, ["sh", "-c", f"mkdir -p {RUN}; rm -f {RUN}/*; sleep 7200"], net)
    return outside


def start_customers(outside, server):
    """Starts the customers outside, and waits until they are connected."""
    words = f"python3 -B /opt/live/outside.py {address_of(server.name)} 443 {DOOR}"
    outside.must("sh", "-c", f"setsid {words} >{RUN}/log 2>&1 </dev/null &")
    if outside.wait_for("outside") is None:
        raise Failed(f"no customers outside: {outside.log()}")


def why_stopped(lab):
    """A helper machine was twice found stopped, and we do not know why. So this is
    kept at once: later its machine is removed, and its lines leave the log."""
    try:
        stopped = lab.stopped()
    except Refused as error:
        stopped = [{"unknown": str(error)}]
    print(f"machines that do not run: {json.dumps(stopped)}", file=sys.stderr)
    return stopped


def shield(live, command):
    """Runs the shield in the live machine, with the same command that a person uses."""
    done = live.run("sh", "-c", SHIELD.format(command))
    try:
        return json.loads(done.stdout)
    except ValueError:
        raise Failed(f"the shield gave no answer: {done.stderr[-300:]}") from None


def live_side(lab, options, folder):
    """Steps 1 to 3. Returns the report, the saved point, and the address of the door.
    The last two are for the other way."""
    net = lab.network()
    outside = outside_machine(lab, options.disk, net)
    live = lab.start(options.disk, [*PROGRAM, options.state, options.how], net)
    if live.wait_for("ready") is None:
        raise Failed(f"the live machine is not in its state: {live.log()}")
    door = [address_of(outside.name), DOOR]
    live.put("door", json.dumps(door))
    start_customers(outside, live)
    if live.ask("door") is not True:
        raise Failed("the live machine does not reach the one outside: the test of a copy means nothing")
    status = shield(live, "status")       # what a person would ask first
    time.sleep(3)

    def now(name):
        """Names what goes on now, so that the requests outside count there."""
        outside.put("now", name)
        time.sleep(0.2)

    look, point, test = tested(lab, live, True, folder, f"{options.state}-live", door, now)
    now("after the copies")
    if options.then:
        live.must("sh", "-c", THEN[options.then])
    why_not = test["why_not"] + rules.unchanged(look, live.ask("look"))
    reply = None
    if not why_not:
        now("upgraded")
        reply = shield(live, "apply")
    now("at the end")
    time.sleep(2)
    return finish(live, outside, {"status": status, "look": look, "test": test,
                                   "why_not": why_not, "applied": reply}), point, door


def finish(live, outside, report):
    """What the live machine and its customers look like at the end."""
    end = live.ask("look")
    live.put("finish", "")
    until = time.monotonic() + 60
    while not (served := live.read("served")).get("finished"):
        if time.monotonic() > until:
            raise Failed(f"the customers did not finish: {live.log()}")
        time.sleep(0.3)
    seen = outside.read("outside")
    wrong = rules.customers(served, seen)
    applied = (report["applied"] or {}).get("state") == "new"
    return {**report, "end": end, "customers": served, "outside": seen, "customers_wrong": wrong,
            "upgraded": applied and end["key_exchange"] == "X25519MLKEM768",
            "processes_kept": report["look"]["processes"] and
            [one["process"] for one in report["look"]["processes"]] == [one["process"] for one in end["processes"]],
            "untouched": rules.same_server(report["look"], end)}


def fresh_side(lab, options, folder, point, door):
    """The same test on nginx started from the disk of the live machine, as it was at the save.
    A start that fails is a result too."""
    fresh = lab.start(lab.disk_of(point), [*PROGRAM, "just-started", options.how])
    if fresh.wait_for("ready") is None:
        return {"starts": False, "log": fresh.log()}
    look, _, test = tested(lab, fresh, False, folder, f"{options.state}-fresh", door)
    return {"starts": True, "look": look, "test": test}


def outcome(side):
    """The result of one way, in words."""
    if side.get("starts") is False:
        return "nginx does not start"
    test = side["test"]
    return "passed" if not test["why_not"] else " and ".join(sorted(test["reasons"])) or "no result"


def main():
    """Runs the experiment, writes its report, and returns the exit code. Errors go into the
    report too, and everything that was made is removed."""
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("state")
    parser.add_argument("folder", type=Path)
    parser.add_argument("--disk", required=True)
    parser.add_argument("--how", choices=["now", "cut"], default="now")
    parser.add_argument("--then", choices=sorted(THEN), help="a planted change, before the upgrade")
    options = parser.parse_args()
    options.folder.mkdir(parents=True, exist_ok=True)
    lab, report = Lab(), {"format": "live 1", "state": options.state, "how": options.how,
                          "planted": options.then, "where": "nested: a GitHub runner"}
    try:
        report["live"], point, door = live_side(lab, options, options.folder)
        report["outcomes"] = {"copy of the live machine": outcome(report["live"])}
        if options.how == "now" and not options.then:
            report["fresh"] = fresh_side(lab, options, options.folder, point, door)
            report["outcomes"]["fresh start from its disk"] = outcome(report["fresh"])
            report["same"] = len(set(report["outcomes"].values())) == 1
    except (Failed, Refused) as error:
        report["error"] = str(error)
        print(f"FAIL: {error}", file=sys.stderr)
        report["stopped"] = why_stopped(lab)
    finally:
        lab.close()
    name = "-".join(word for word in (options.state, "cut" * (options.how == "cut"), options.then) if word)
    (options.folder / f"{name}.json").write_text(json.dumps(report, indent=1) + "\n")
    print(json.dumps({key: report.get(key) for key in ("state", "how", "planted", "outcomes", "same", "error")}))
    return 1 if "error" in report else 0


if __name__ == "__main__":
    sys.exit(main())
