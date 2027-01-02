"""The client outside. Holds connections through a public port, and writes down each line.

usage: client.py ADDRESS PORT FOLDER
Runs in a network namespace of its own (cluster.sh), so its packets arrive on the card that
Virtax serves. It makes three connections:
  ask    sends a numbered line each 50 ms, also while no answer comes
  push   sends nothing after its first line, and gets lines that the machine sends by itself
  idle   sends one line only when FOLDER/poke is touched
For FOLDER/late-NAME it opens one more connection, as a new customer would, and says how long
that took. It ends at FOLDER/stop. It writes FOLDER/client.jsonl and judges nothing.
"""
import json
import socket
import sys
import threading
import time
from pathlib import Path

ADDRESS, PORT, OUT = sys.argv[1], int(sys.argv[2]), Path(sys.argv[3])
EVERY, LOCK = 0.05, threading.Lock()
BOOK = open(OUT / "client.jsonl", "w", encoding="utf-8", buffering=1)


def write(name, what, **more):
    """One line in the book, with the time of day that hold.py uses too."""
    with LOCK:
        BOOK.write(json.dumps({"at": round(time.time(), 4), "line": name, "what": what, **more}) + "\n")


def connect(name):
    """A connection with its name said."""
    line = socket.create_connection((ADDRESS, PORT), timeout=150)
    line.settimeout(None)
    line.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    line.sendall(f"{name}\n".encode())
    write(name, "open", own_port=line.getsockname()[1])
    return line


def read(name, line):
    """Writes down every line that comes, and how the connection ended."""
    try:
        for got in line.makefile("r"):
            pushed = got.startswith("p ")
            write(name, "pushed" if pushed else "got", number=int(got.split()[-1]))
        write(name, "end", why="the other side closed it")
    except OSError as error:
        write(name, "end", why=f"{type(error).__name__}: {error}")


def send(name, line, number):
    """Sends one numbered line. Returns whether the connection took it."""
    try:
        line.sendall(f"{number}\n".encode())
        write(name, "sent", number=number)
        return True
    except OSError as error:
        write(name, "end", why=f"{type(error).__name__}: {error}")
        return False


def late(name):
    """A new customer, who comes while the machine may not be there."""
    begun = time.monotonic()
    try:
        with connect(name) as line:
            line.sendall(b"1\n")
            line.settimeout(150)
            answer = line.recv(10)
        write(name, "late", seconds=round(time.monotonic() - begun, 3), right=answer == b"1\n")
    except OSError as error:
        write(name, "late", seconds=round(time.monotonic() - begun, 3), why=f"{type(error).__name__}: {error}")


def main():
    lines = {name: connect(name) for name in ("ask", "push", "idle")}
    for name, line in lines.items():
        threading.Thread(target=read, args=(name, line), daemon=True).start()
    number, pokes, asking, seen = 0, 0, True, set()
    while not (OUT / "stop").exists():
        if asking:
            number += 1
            asking = send("ask", lines["ask"], number)
        if (OUT / "poke").exists():
            (OUT / "poke").unlink()
            pokes += 1
            send("idle", lines["idle"], pokes)
        for path in OUT.glob("late-*"):
            if path.name not in seen:
                seen.add(path.name)
                threading.Thread(target=late, args=(path.name,), daemon=True).start()
        time.sleep(EVERY)
    write("client", "stop")


main()
