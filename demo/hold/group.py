"""Two machines with a connection between them go through the whole frame of a change.

Both are hibernated at one time. Copies are made from what was saved, in another network.
A file is changed in one copy. The copies are hibernated, and the originals are woken. This
is the way of a change that is called off. It writes down each time, and the bytes saved.

usage: group.py FOLDER IMAGE MIB late|early|between
late     all memory is saved while the clients wait
early    a point of each machine is saved before, while they serve
between  a planted fault: B is saved, runs on for a second, and only then A is saved. So A
         knows answers that the saved B never gave. The check must find that.
Writes FOLDER/group.json. Ends with 1 when something is wrong.
"""
import concurrent.futures
import json
import sys
import time
from pathlib import Path

import virtax
from virtax import ask, both, phase, pool, status, timed, until, visit, vx

NAME = "hold-b.test"


def capture(machine):
    """A point of a machine, whole in the pool."""
    point = ask("machine", "capture", machine, "--name", f"of-{machine}")["id"]
    vx("point", "wait", point)
    return point


def sleep_now(machine):
    return timed(vx, "machine", "hibernate", machine, "--wait")[0]


def wake(machine):
    return timed(vx, "machine", "wake", machine, "--wait")[0]


def copy_of(point, name, network):
    """A machine that goes on from a point, in another network."""
    (boot,) = [one["disk"] for one in ask("point", "get", point)["disks"] if one["name"] == "boot"]
    disk = ask("disk", "copy", boot, "--name", name)["id"]
    vx("disk", "wait", disk)
    return ask("machine", "create", disk, "--point", point, "--name", name, "--net", f"eth0={network}", "--wait")["id"]


def inside(machine, script):
    """Runs a shell line in a machine."""
    return vx("machine", "exec", machine, "--no-terminal", "--", "sh", "-c", script).strip()


class Steps:
    """The steps in their order, each with its time and with the pool after it."""

    def __init__(self):
        self.rows = [{"step": "begin", "pool": pool()}]

    def do(self, name, what, *lists):
        """One step for several machines at one time."""
        took, result = timed(both, what, *lists)
        self.rows.append({"step": name, **took, "pool": pool()})
        print(name, took["s"], "s", flush=True)
        return result


def same_instant(first, second):
    """What does not fit between two saved machines: nobody may know an answer that the other
    has not given, or have got a line that the other has not sent."""
    answered, sent = first["out"]["last"], first["out"]["sent"]
    got = second["in"]["neighbour"]["last"]
    return [] if answered <= got <= sent else [f"A sent {sent} and knows {answered} answers, B got {got}"]


def copies(steps, points, pair):
    """Copies of both, one of them changed, and then hibernated. Returns them and what is wrong."""
    network = ask("network", "create", "--name", "hold-copies")["id"]
    made = steps.do("create the copies", copy_of, points, ["copy-a", "copy-b"], [network] * 2)
    first, second = both(status, made)
    wrong = same_instant(first, second)
    wrong += ["a copy has another memory" for new, old in zip((first, second), pair, strict=True)
              if (new["marker"], new["boot"]) != (old["marker"], old["boot"])]
    steps.do("change a file in one copy", inside, made[:1], ["echo new >/changed && sync"])
    steps.do("hibernate the copies", sleep_now, made)
    return made, {"a": first, "b": second}, wrong


def streaming(client, woken):
    """What is wrong with the connection where only the machine speaks, after the wake."""
    def speaks():
        return any(one["at"] > woken and one["line"] == "push" and one["what"] == "pushed" for one in client.book())
    try:
        until(speaks, 60, "the machine is not heard")
        return []
    except virtax.Broken:
        return ["push: nothing for 60 s after the wake"]


def after(originals, before, client, woken):
    """What is wrong with the originals after they were woken."""
    def goes_on():
        now = status(originals[0])
        return now["out"]["last"] > before[0]["out"]["last"] + 100 or now["out"]["ended"]
    until(goes_on, 150, "the connection between the originals does not go on")
    until(lambda: any(one["at"] > woken and one["line"] == "ask" and one["what"] == "got" for one in client.book()),
          150, "the client outside gets no answers")
    now, wrong = both(status, originals, ["whole"] * 2), streaming(client, woken)
    for name, new, old in zip("AB", now, before, strict=True):
        if (new["marker"], new["boot"]) != (old["marker"], old["boot"]) or not new["memory_right"]:
            wrong.append(f"{name} has another memory")
    line = now[0]["out"]
    if line["ended"] or line["wrong"] or now[1]["in"]["neighbour"]["wrong"]:
        wrong.append(f"the connection between them: {line}, {now[1]['in']['neighbour']}")
    wrong += [f"outside, {one['line']} ended: {one['why']}" for one in client.book() if one["what"] == "end"]
    if inside(originals[0], "test -e /changed && echo yes || echo no") != "no":
        wrong.append("the change is in the original")
    return now, wrong


def hold(steps, how, pair):
    """Brings both machines to rest in the pool. Returns their saved points."""
    early = steps.do("save early, while they serve", capture, pair) if how == "early" else []
    if early:
        time.sleep(2)
    if how == "between":
        steps.do("hibernate B", sleep_now, pair[1:])
        (second,) = steps.do("a point of B", capture, pair[1:])
        steps.do("wake B, the fault", wake, pair[1:])
        known = status(pair[0])["out"]["last"]
        until(lambda: status(pair[0])["out"]["last"] > known + 20, 90, "A and B do not go on")
        steps.do("hibernate A", sleep_now, pair[:1])
        (first,) = steps.do("a point of A", capture, pair[:1])
        steps.do("hibernate B again", sleep_now, pair[1:])
        return [first, second]
    steps.do("hibernate both", sleep_now, pair)
    return steps.do("points of both", capture, pair)


class Visitor:
    """A third machine, which looks B up by its name and calls it while B is held."""

    def __init__(self, disk, network, held):
        vx("machine", "names", held, "eth0", NAME)
        self.machine = virtax.start("hold-c", disk, network, 0)
        until(lambda: visit(self.machine, NAME)["served"], 60, "B is not found by its name while it runs")
        self._thread = concurrent.futures.ThreadPoolExecutor(1)
        self._going = None

    def goes(self):
        self._going = self._thread.submit(visit, self.machine, NAME)

    def came_back(self):
        """How the visit went, and what is wrong with it."""
        went = self._going.result(150)
        return went, [] if went["served"] else [f"name: a visitor in the hold was not served: {went['step']}, {went['why']}"]


def run(out, image, mib, how):
    network, disk = ask("network", "create", "--name", "hold-group")["id"], virtax.boot_disk(image)
    b = virtax.start("hold-b", disk, network, mib)
    a = virtax.start("hold-a", disk, network, mib, virtax.address(b))
    until(lambda: status(a)["out"]["last"] > 20, 60, "A gets no answers from B")
    visitor = Visitor(disk, network, b)
    client, steps = virtax.Client(out, a), Steps()
    before = both(status, (a, b))
    points = hold(steps, how, (a, b))
    visitor.goes()
    made, known, wrong = copies(steps, points, before)
    steps.do("wake the originals", wake, (a, b))
    now, broken = after((a, b), before, client, steps.rows[-1]["from"])
    visited, refused = visitor.came_back()
    wrong += broken + refused
    both(wake, made)
    changed = inside(made[0], "cat /changed")
    wrong += [] if changed == "new" else [f"the copy lost its change: {changed}"]
    client.stop()
    rows = steps.rows
    held = next(row for row in rows if row["step"].startswith("hibernate"))
    asked = [one["at"] for one in client.book() if one["line"] == "ask" and one["what"] == "got"]
    silent = max(second - first for first, second in zip(asked, asked[1:], strict=False))
    return {"mib": mib, "how": how, "steps": rows, "held_s": round(rows[-1]["to"] - held["from"], 3),
            "client_silent_s": round(silent, 3), "visit": visited,
            "phases": [phase(one) for one in (a, b)],
            "before": before, "copies": known, "after": now, "wrong": wrong}


if __name__ == "__main__":
    folder = Path(sys.argv[1]).resolve()
    folder.mkdir(parents=True, exist_ok=True)
    result = run(folder, sys.argv[2], int(sys.argv[3]), sys.argv[4])
    (folder / "group.json").write_text(json.dumps(result, indent=1) + "\n")
    print("held", result["held_s"], "s, the client heard nothing for", result["client_silent_s"], "s")
    print("WRONG: " + "; ".join(result["wrong"]) if result["wrong"] else "PASS: memory, disks and connections are right")
    sys.exit(1 if result["wrong"] else 0)
