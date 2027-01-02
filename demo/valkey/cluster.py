"""Does a Valkey cluster heal when links break during its election?

Valkey is a database in memory. A primary serves keys, and its replica holds a copy
of them. Three primaries and three replicas run in one machine, unchanged, each with
an address of its own. One primary is killed. Once every node agrees that it
failed, one question decides which of the 20 directed links between the five
live nodes are cut while the election runs. The cluster heals if one replica
takes over in time and every key is there.

usage: cluster.py draw|ignore     ask /dev/qpu0 which links; ignore cuts none
       cluster.py given [LINK...] cut these, and print what happened as JSON
"""

import itertools
import json
import os
import signal
import subprocess
import sys
import time

from qpu import Qpu

NODES = [f"127.0.0.{number}" for number in range(11, 17)]
PORT, BUS = "7000", "17000"
KEYS = 300
CUT_SECONDS = 3                           # then the links are put back
HEAL_SECONDS = 10                         # from the cut: a cluster that needs longer fails


def cli(node, *words, text=None):
    """What valkey-cli prints. Empty when the node does not answer."""
    return subprocess.run(["valkey-cli", "-h", node, "-p", PORT, *words], input=text,
                          capture_output=True, text=True, check=False).stdout


def wait(what, is_so, seconds=60):
    """Waits until `is_so()`. Ends the program, without a verdict, if it takes too long."""
    until = time.monotonic() + seconds
    while not is_so():
        if time.monotonic() > until:
            raise SystemExit(f"after {seconds} s still not so: {what}")
        time.sleep(0.05)


def view(node):
    """How `node` sees the cluster: address -> (flags, id, primary's id, slots)."""
    lines = [line.split() for line in cli(node, "cluster", "nodes").splitlines()]
    return {line[1].split(":")[0]: (line[2].split(","), line[0], line[3], line[8:])
            for line in lines}


def start():
    """Starts the six nodes, joins them into a cluster, and writes the keys."""
    for node in NODES:
        # A replica loads what it was sent from a file here: never a shared one.
        os.mkdir(f"/tmp/{node}")
        subprocess.run(
            ["valkey-server", "--bind", node, "--bind-source-addr", node, "--port", PORT,
             "--cluster-enabled", "yes", "--cluster-config-file", f"/tmp/{node}.conf",
             "--daemonize", "yes", "--pidfile", f"/tmp/{node}.pid", "--dir", f"/tmp/{node}",
             "--logfile", f"/tmp/{node}.log", "--save", ""], check=True, stdout=subprocess.DEVNULL)
    wait("all nodes answer", lambda: all(cli(node, "ping") == "PONG\n" for node in NODES))
    subprocess.run(["valkey-cli", "--cluster", "create", *(f"{node}:{PORT}" for node in NODES),
                    "--cluster-replicas", "1", "--cluster-yes"], check=True,
                   stdout=subprocess.DEVNULL)
    wait("the cluster is whole", lambda: all(
        "cluster_state:ok" in cli(node, "cluster", "info") and len(view(node)) == 6
        for node in NODES))
    cli(NODES[0], "-c", text="".join(f"set key{n} {n}\n" for n in range(KEYS)))
    wait("each replica holds the keys of its primary", copied)


def copied():
    """Whether there are three replicas, each with as many keys as its primary."""
    seen = view(NODES[0])
    address = {identity: node for node, (_, identity, *_) in seen.items()}
    pairs = [(node, address[primary]) for node, (flags, _, primary, _) in seen.items()
             if "slave" in flags]
    return len({primary for _, primary in pairs}) == 3 and all(
        "master_link_status:up" in cli(node, "info", "replication")
        and cli(node, "dbsize") == cli(primary, "dbsize") for node, primary in pairs)


def kill_a_primary():
    """Kills one, holds the election back, and returns the nodes that live on."""
    dead = NODES[0]
    alive = [node for node in NODES if node != dead]
    for node in alive:
        cli(node, "config", "set", "cluster-replica-no-failover", "yes")
    with open(f"/tmp/{dead}.pid") as pid:
        os.kill(int(pid.read()), signal.SIGKILL)
    wait("all agree that it failed",
         lambda: all("fail" in view(node)[dead][0] for node in alive), 90)
    return alive


def rule(change, link):
    """Adds (-A) or deletes (-D) the rule that cuts a link. A link is the connection
    on which its first node sends to its second."""
    subprocess.run(["iptables-legacy", change, "INPUT", "-i", "lo", "-p", "tcp", "-s", link[0],
                    "-d", link[1], "--dport", BUS, "-j", "REJECT", "--reject-with", "tcp-reset"],
                   check=True)


def healed(alive):
    """Whether three live primaries serve slots, and each node says that all is well."""
    primaries = [node for node, (flags, _, _, slots) in view(alive[0]).items()
                 if "master" in flags and "fail" not in flags and slots]
    return len(primaries) == 3 and all(
        "cluster_state:ok" in cli(node, "cluster", "info") for node in alive)


def elect(alive, cut):
    """Runs the election with these links cut. Returns (healed, note)."""
    began = time.monotonic()
    for link in cut:
        rule("-A", link)
    for node in alive:
        cli(node, "config", "set", "cluster-replica-no-failover", "no")
    links_back = False
    while time.monotonic() - began < HEAL_SECONDS:
        if not links_back and time.monotonic() - began > CUT_SECONDS:
            links_back = True
            for link in cut:
                rule("-D", link)
        if healed(alive):
            took = time.monotonic() - began
            got = cli(alive[0], "-c", text="".join(f"get key{n}\n" for n in range(KEYS)))
            missing = KEYS - len(set(got.split()) & {str(n) for n in range(KEYS)})
            return not missing, f"healed in {took:.1f} s, {missing} keys missing"
        time.sleep(0.05)
    return False, f"not healed in {HEAL_SECONDS} s"


def main(mode, given):
    began = time.monotonic()
    start()
    alive = kill_a_primary()
    warm = time.monotonic() - began
    links = list(itertools.permutations(alive, 2))
    if mode == "given":
        good, note = elect(alive, [links[int(number)] for number in given])
        print(json.dumps({"links": given, "healed": good, "note": note, "warm_seconds": warm,
                          "seconds": time.monotonic() - began}))
        return
    qpu = Qpu()
    drawn = qpu.draw("links")
    good, note = elect(alive, [] if mode == "ignore" else [links[number] for number in drawn])
    names = " ".join(f"{a[-2:]}>{b[-2:]}" for a, b in (links[number] for number in drawn))
    qpu.verdict(good, f"{names or 'no link'}: {note}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2:])
