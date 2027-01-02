"""Runs in a machine: answers numbered lines, and sends numbered lines to a neighbour.

Everything that this program knows is only in the machine's memory. So a machine that
lost its memory, or one that answered twice, shows it.

usage: guest.py MIB [NEIGHBOUR]    serve; MIB of memory are written once and never again
       guest.py status [whole]     prints what the program knows, as JSON
       guest.py visit NAME         looks the name up, connects, asks once, and prints how that went

On port 7000 each line `NUMBER` gets the answer `NUMBER`. The first line of a connection is
its name. To a connection named push-... the machine also sends a line `p NUMBER` by itself.
"""
import hashlib
import json
import os
import secrets
import socket
import sys
import threading
import time
from pathlib import Path

PORT, ASK, EVERY = 7000, 7001, 0.05
KNOWN = {"marker": secrets.token_hex(8), "in": {}, "out": None}


def follow(row, number):
    """Notes a number that came. It must be the one after the last."""
    if number != row["last"] + 1 and len(row["wrong"]) < 20:
        row["wrong"].append([row["last"], number])
    row["last"] = number


def push(caller, row, lock):
    """Sends a line by itself again and again, as a server that streams."""
    try:
        while True:
            with lock:
                caller.sendall(f"p {row['pushed'] + 1}\n".encode())
            row["pushed"] += 1
            time.sleep(EVERY)
    except OSError as error:
        row["push_ended"] = str(error)


def serve_one(caller):
    """One connection, until its end."""
    lines = caller.makefile("r")
    name = lines.readline().strip()
    row = KNOWN["in"][name] = {"last": 0, "wrong": [], "pushed": 0, "ended": None}
    lock = threading.Lock()
    if name.startswith("push"):
        threading.Thread(target=push, args=(caller, row, lock), daemon=True).start()
    try:
        for line in lines:
            follow(row, int(line))
            with lock:
                caller.sendall(line.encode())
        row["ended"] = "closed"
    except OSError as error:
        row["ended"] = str(error)


def listen(port, each):
    """Answers every caller of a port in a thread of its own."""
    door = socket.create_server(("", port), backlog=64)
    while True:
        caller, _ = door.accept()
        caller.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        threading.Thread(target=each, args=(caller,), daemon=True).start()


def talk(neighbour):
    """Sends 1, 2, 3 ... to the neighbour on one connection, each after the answer before."""
    row = KNOWN["out"] = {"sent": 0, "last": 0, "wrong": [], "longest_s": 0.0, "ended": None}
    try:
        line = socket.create_connection((neighbour, PORT), timeout=30)
        line.settimeout(None)
        line.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        answers = line.makefile("r")
        line.sendall(b"neighbour\n")
        while True:
            begun = time.monotonic()
            # Counted before it leaves: whoever got it can never know more than we do.
            row["sent"] += 1
            line.sendall(f"{row['sent']}\n".encode())
            follow(row, int(answers.readline()))
            row["longest_s"] = max(row["longest_s"], round(time.monotonic() - begun, 3))
            time.sleep(EVERY)
    except (OSError, ValueError) as error:
        row["ended"] = f"{type(error).__name__}: {error}"


def tell(caller):
    """Answers the question for the state. `whole` also reads all of the written memory."""
    whole = caller.makefile("r").readline().strip() == "whole"
    said = {**KNOWN, "boot": Path("/proc/sys/kernel/random/boot_id").read_text().strip(),
            "uptime": time.monotonic(), "hour": time.time()}
    if whole:
        said["memory_right"] = hashlib.sha256(BALLAST).hexdigest() == WRITTEN
    caller.sendall(json.dumps(said).encode())
    caller.close()


def visit(name):
    """A new customer inside the cluster, who knows only the machine's name."""
    begun, step = time.monotonic(), "look up"
    try:
        address = socket.gethostbyname(name)
        step = "connect"
        with socket.create_connection((address, PORT), timeout=100) as line:
            line.sendall(b"visit-%s\n1\n" % secrets.token_hex(4).encode())
            step = "answer"
            right = line.makefile("r").readline() == "1\n"
        said = {"served": right}
    except OSError as error:
        said = {"served": False, "step": step, "why": f"{type(error).__name__}: {error}"}
    print(json.dumps({**said, "seconds": round(time.monotonic() - begun, 3)}))


if __name__ == "__main__":
    if sys.argv[1] == "visit":
        visit(sys.argv[2])
        raise SystemExit
    if sys.argv[1] == "status":
        with socket.create_connection(("127.0.0.1", ASK), timeout=60) as question:
            question.sendall(("".join(sys.argv[2:]) + "\n").encode())
            print(question.makefile("r").read())
        raise SystemExit
    # Random words: memory that is all alike would be saved in less room.
    BALLAST = bytearray(int(sys.argv[1]) << 20)
    for at in range(0, len(BALLAST), 1 << 20):
        BALLAST[at:at + (1 << 20)] = os.urandom(1 << 20)
    WRITTEN = hashlib.sha256(BALLAST).hexdigest()
    threading.Thread(target=listen, args=(ASK, tell), daemon=True).start()
    if len(sys.argv) > 2:
        threading.Thread(target=talk, args=(sys.argv[2],), daemon=True).start()
    listen(PORT, serve_one)
