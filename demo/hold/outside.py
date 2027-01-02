"""One machine with a client outside is hibernated for some seconds, and woken.

Does the client's connection go on? What does the client see while the machine is away?
usage: outside.py FOLDER IMAGE MIB SECONDS...
Writes FOLDER/outside.json. Ends with 1 when a connection broke or a line was lost or doubled.
"""
import json
import sys
import time
from pathlib import Path

import virtax
from virtax import ask, phase, status, timed, until, vx


def hold(client, machine, seconds):
    """One hibernation and one wake. Returns its times, and what Virtax and Linux said."""
    asleep, _ = timed(vx, "machine", "hibernate", machine, "--wait")
    late = f"late-{seconds}"
    (client.out / late).touch()
    time.sleep(max(0.0, asleep["to"] + seconds - time.time()))
    before = {"phase": phase(machine), "sockets": client.sockets()}
    awake, _ = timed(vx, "machine", "wake", machine, "--wait")
    (client.out / "poke").touch()
    return {"seconds": seconds, "hibernate": asleep, "while_away": before, "wake": awake, "late": late}


def first(book, line, what, after):
    """When the first line of this kind came after an instant, or None."""
    return min((one["at"] for one in book if one["line"] == line and one["what"] == what and one["at"] > after), default=None)


def seen(book, row):
    """What the client saw of one hold: the silence, and how soon each connection went on."""
    begun, awake = row["hibernate"]["from"], row["wake"]["to"]
    found = {}
    for line, what in (("ask", "got"), ("push", "pushed"), ("idle", "got")):
        again = first(book, line, what, row["wake"]["from"])
        last = max(one["at"] for one in book if one["line"] == line and one["what"] == what and one["at"] < row["wake"]["from"]) \
            if line != "idle" else begun
        found[line] = {"silent_s": again and round(again - last, 3), "after_wake_s": again and round(again - awake, 3)}
    found["late"] = [one for one in book if one["line"] == row["late"] and one["what"] == "late"]
    return found


def caught_up(client, since):
    """Whether all of the connections went on after this instant, and nothing more is open."""
    book = client.book()
    sent = max(one["number"] for one in book if one["line"] == "ask" and one["what"] == "sent")
    got = max(one["number"] for one in book if one["line"] == "ask" and one["what"] == "got")
    return sent - got < 5 and first(book, "push", "pushed", since) and first(book, "idle", "got", since)


def judge(client, before, after):
    """All that is wrong, in words. Nothing is wrong when this is empty."""
    book, wrong = client.book(), []
    for line, what in (("ask", "got"), ("push", "pushed"), ("idle", "got")):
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


def run(out, image, mib, holds):
    """All holds, one after the other, on the same connections."""
    network = ask("network", "create", "--name", "hold-outside")["id"]
    machine = virtax.start("hold-outside", virtax.boot_disk(image), network, mib)
    client, rows = virtax.Client(out, machine), []
    before, stuck = status(machine), None
    for seconds in holds:
        row = hold(client, machine, seconds)
        rows.append(row)
        try:
            until(lambda woken=row["wake"]["from"]: caught_up(client, woken), 150, "the connections do not go on")
        except virtax.Broken as error:
            stuck = f"after {seconds} s away: {error}"
        row["client"] = seen(client.book(), row)
        print(seconds, json.dumps({key: row[key] for key in ("hibernate", "wake", "client")}), flush=True)
        if stuck:
            break
    after = status(machine, "whole")
    client.stop()
    packets = (out / "packets.txt").read_text(encoding="utf-8").splitlines()
    alarms = [line for line in packets if "Flags [R" in line or "ICMP" in line]
    wrong = judge(client, before, after) + ([stuck] if stuck else [])
    return {"mib": mib, "holds": rows, "resets_and_icmp": alarms[:40], "after": after, "wrong": wrong}


if __name__ == "__main__":
    folder = Path(sys.argv[1]).resolve()
    folder.mkdir(parents=True, exist_ok=True)
    result = run(folder, sys.argv[2], int(sys.argv[3]), [float(one) for one in sys.argv[4:]])
    (folder / "outside.json").write_text(json.dumps(result, indent=1) + "\n")
    print("WRONG: " + "; ".join(result["wrong"]) if result["wrong"] else "PASS: one connection, each line once")
    sys.exit(1 if result["wrong"] else 0)
