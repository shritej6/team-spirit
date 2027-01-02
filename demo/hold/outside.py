"""One machine with a client outside is hibernated for some seconds, and woken.

Does each of the client's connections go on? What does the client see while the machine is away?
usage: outside.py FOLDER IMAGE MIB here|other SECONDS...
here   the machine wakes on the server where it slept
other  that server takes no machines during the wake, so the other server has to
Writes FOLDER/outside.json. Ends with 1 when a connection broke, a line was lost or doubled, or
a connection went on only after the client had sent something.
"""
import json
import sys
import time
from pathlib import Path

import virtax
from virtax import ask, phase, status, timed, until, vx

LINES = (("ask", "got"), ("push", "pushed"), ("push-alive", "pushed"), ("idle", "got"))
# TCP asks again after twice the time of the try before. So a line that lives speaks again
# after at most as long as the machine was away, and a little more.
SPARE = 40


def server(machine):
    """The server that the machine is on now."""
    return ask("machine", "get", machine)["on"]


def wake(machine, where, home):
    """Wakes the machine here or on the other server. Returns the time it took."""
    if where == "other":
        vx("node", "exclude", home)
    try:
        return timed(vx, "machine", "wake", machine, "--wait")[0]
    finally:
        if where == "other":
            vx("node", "include", home)


def hold(client, machine, seconds, where):
    """One hibernation and one wake. Returns its times, and what Virtax and Linux said."""
    home = server(machine)
    asleep, _ = timed(vx, "machine", "hibernate", machine, "--wait")
    late = f"late-{seconds}"
    (client.out / late).touch()
    time.sleep(max(0.0, asleep["to"] + seconds - time.time()))
    before = {"phase": phase(machine), "sockets": client.sockets()}
    awake = wake(machine, where, home)
    (client.out / "poke").touch()
    return {"seconds": seconds, "hibernate": asleep, "while_away": before, "wake": awake, "late": late,
            "servers": [home, server(machine)]}


def first(book, line, what, after):
    """When the first line of this kind came after an instant, or None."""
    return min((one["at"] for one in book if one["line"] == line and one["what"] == what and one["at"] > after), default=None)


def seen(book, row):
    """What the client saw of one hold: the silence, and how soon each connection went on."""
    woken, found = row["wake"], {}
    for line, what in LINES:
        again = first(book, line, what, woken["from"])
        last = max(one["at"] for one in book if one["line"] == line and one["what"] == what and one["at"] < woken["from"]) \
            if line != "idle" else row["hibernate"]["from"]
        found[line] = {"silent_s": again and round(again - last, 3), "after_wake_s": again and round(again - woken["to"], 3)}
    found["late"] = [one for one in book if one["line"] == row["late"] and one["what"] == "late"]
    return found


def silent(client, since):
    """The connections that have not gone on since an instant."""
    book = client.book()
    return [line for line, what in LINES if not first(book, line, what, since)]


def caught_up(client):
    """Whether all that the client asked has its answer, but for what is on its way."""
    book = client.book()
    sent, got = (max(one["number"] for one in book if one["line"] == "ask" and one["what"] == what) for what in ("sent", "got"))
    return sent - got < 5


def settle(client, row):
    """Waits until each connection goes on, each on its own. Returns what is wrong."""
    away = row["wake"]["to"] - row["hibernate"]["from"]
    woken, wrong = row["wake"]["from"], []
    try:
        until(lambda: not silent(client, woken), 2 * away + SPARE, "not all go on")
    except virtax.Broken:
        row["silent"] = silent(client, woken)
        wrong = [f"{line}: nothing for {2 * away + SPARE:.0f} s after {row['seconds']} s away" for line in row["silent"]]
    if row.get("silent") == ["push"]:
        row["nudged"] = time.time()
        (client.out / "nudge").touch()
        try:
            until(lambda: not silent(client, woken), 2 * away + SPARE, "push stays silent")
            wrong = [f"push: went on only when the client sent something, after {row['seconds']} s away"]
        except virtax.Broken:
            wrong = [f"push: never went on after {row['seconds']} s away"]
    until(lambda: caught_up(client), 60, "the client waits for its answers")
    return wrong


def judge(client, before, after):
    """All that is wrong, in words. Nothing is wrong when this is empty."""
    book, wrong = client.book(), []
    for line, what in LINES:
        numbers = [one["number"] for one in book if one["line"] == line and one["what"] == what]
        if numbers != list(range(1, len(numbers) + 1)):
            wrong.append(f"{line}: the client got its lines with a hole or a repeat")
        if after["in"][line]["wrong"]:
            wrong.append(f"{line}: the machine got {after['in'][line]['wrong']}")
    wrong += [f"{one['line']} ended: {one['why']}" for one in book if one["what"] == "end"]
    wrong += [f"{key} changed" for key in ("marker", "boot") if before[key] != after[key]]
    if not after.get("memory_right"):
        wrong.append("the written memory is not the same")
    return wrong


def run(out, image, mib, where, holds):
    """All holds, one after the other, on the same connections."""
    network = ask("network", "create", "--name", "hold-outside")["id"]
    machine = virtax.start("hold-outside", virtax.boot_disk(image), network, mib)
    client, rows, wrong = virtax.Client(out, machine), [], []
    before = status(machine)
    for seconds in holds:
        row = hold(client, machine, seconds, where)
        rows.append(row)
        wrong += settle(client, row)
        if (row["servers"][0] != row["servers"][1]) != (where == "other"):
            wrong.append(f"it woke on {row['servers'][1]}, which is not what this test is about")
        row["client"] = seen(client.book(), row)
        print(seconds, json.dumps({key: row[key] for key in ("hibernate", "wake", "servers", "client")}), flush=True)
    after = status(machine, "whole")
    client.stop()
    packets = (out / "packets.txt").read_text(encoding="utf-8").splitlines()
    alarms = [line for line in packets if "Flags [R" in line or "ICMP" in line]
    return {"mib": mib, "where": where, "holds": rows, "resets_and_icmp": alarms[:40], "after": after,
            "wrong": wrong + judge(client, before, after)}


if __name__ == "__main__":
    folder = Path(sys.argv[1]).resolve()
    folder.mkdir(parents=True, exist_ok=True)
    result = run(folder, sys.argv[2], int(sys.argv[3]), sys.argv[4], [float(one) for one in sys.argv[5:]])
    (folder / "outside.json").write_text(json.dumps(result, indent=1) + "\n")
    print("WRONG: " + "; ".join(result["wrong"]) if result["wrong"] else "PASS: every connection went on by itself, each line once")
    sys.exit(1 if result["wrong"] else 0)
