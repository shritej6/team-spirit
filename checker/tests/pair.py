"""One machine of a pair, for the checker's own tests. The pair talks over a Unix socket.

usage: pair.py sender|receiver SOCKET [--forget-z]     teleportation, one shared register
       pair.py fair|tilted SOCKET [--fault=...]        a coin each, asked at the same time

The fair coin gives 1 half of the time, the tilted one with (2 - sqrt 2)/4. `fair` hears the
other's result and gives the verdict: fail when only the tilted coin shows 1.
--fault=two lets `tilted` give a verdict too, always pass. --fault=mute gives none at all.
--fault=slow makes `tilted` ask late.
"""
import socket
import sys
import time

from teleport import ask, gates, say


def listen(path):
    with socket.socket(socket.AF_UNIX) as server:
        server.bind(path)
        server.listen()
        with server.accept()[0] as friend:
            return friend.recv(2).decode()


def send(path, text):
    for _ in range(500):
        with socket.socket(socket.AF_UNIX) as friend:
            try:
                friend.connect(path)
            except (FileNotFoundError, ConnectionRefusedError):
                time.sleep(0.01)
                continue
            friend.sendall(text.encode())
            return
    sys.exit("the other machine does not listen")


def measure(qubit):
    reply = ask("MEASURE", qubit=qubit)
    if "error" in reply:
        sys.exit(1)
    return reply["value"]


def sender(path):
    ask("RESET", qubits=3)
    gates("H-0 T-0 H-1 CX-1-2 CX-0-1 H-0")
    send(path, f"{measure(0)}{measure(1)}")


def receiver(path):
    z, x = listen(path)
    if x == "1":
        gates("X-2")
    if z == "1" and "--forget-z" not in sys.argv:
        gates("Z-2")
    gates("Z-2 S-2 T-2 H-2")
    say("fail" if measure(2) else "pass")


def tilted(path):
    ask("RESET", qubits=1)
    gates("H-0 T-0 H-0")
    if "--fault=slow" in sys.argv:
        time.sleep(0.5)
    send(path, str(measure(0)))
    if "--fault=two" in sys.argv:
        say("pass")


def fair(path):
    ask("RESET", qubits=1)
    gates("H-0")
    mine = measure(0)
    other = listen(path) == "1"
    if "--fault=mute" not in sys.argv:
        say("fail" if other and not mine else "pass")


{"sender": sender, "receiver": receiver, "fair": fair, "tilted": tilted}[sys.argv[1]](sys.argv[2])
