"""Quantum teleportation as a program under test, for the checker's own tests.

It speaks the JSON requests of checker/README.md, and is an example of them.
--forget-z leaves out one correction, so half of the worlds fail.
--draw instead asks for errors from the model "three" and fails when error 1 happened.
--table instead asks for a recorded shot from the table "shots" and fails on outcome 2.
--fault=flaky|silent|extra|hang|early|garbage misbehaves on purpose.
"""
import json
import random
import sys
import time


def ask(cmd, **fields):
    """Sends one request and returns the reply."""
    print(json.dumps({"cmd": cmd, **fields}), flush=True)
    return json.loads(sys.stdin.readline())


def say(result):
    """Gives the verdict. No reply comes back."""
    print(json.dumps({"cmd": "VERDICT", "result": result, "note": ""}), flush=True)


def gates(text):
    """Applies gates written as 'H-0 CX-1-2': the name, then its qubits."""
    for word in text.split():
        name, *qubits = word.split("-")
        ask("GATE", gate=name, qubits=[int(q) for q in qubits])


def teleport(forget_z):
    """Moves the state of qubit 0 to qubit 2. Returns whether the right state arrived."""
    ask("RESET", qubits=3)
    gates("H-0 T-0 H-1 CX-1-2 CX-0-1 H-0")
    z, x = ask("MEASURE", qubit=0)["value"], ask("MEASURE", qubit=1)["value"]
    if x:
        gates("X-2")
    if z and not forget_z:
        gates("Z-2")
    gates("Z-2 S-2 T-2 H-2")  # undo the preparation: only the right state gives 0
    return ask("MEASURE", qubit=2)["value"] == 0


def main():
    fault = next((a.partition("=")[2] for a in sys.argv if a.startswith("--fault=")), "")
    if fault == "early":
        return ask("VERDICT", result="pass", note="")
    if fault == "garbage":
        return print("hello", flush=True)
    if "--draw" in sys.argv:
        good = 1 not in ask("DRAW", model="three")["errors"]
    elif "--table" in sys.argv:
        good = ask("DRAW", model="shots")["outcome"] != 2
    else:
        good = teleport("--forget-z" in sys.argv)
    if fault == "extra":
        gates("H-0")
        ask("MEASURE", qubit=0)
    if fault == "hang":
        time.sleep(60)
    if fault == "silent":
        return None
    if fault == "flaky":
        good = random.random() < 0.5
    say("pass" if good else "fail")


if __name__ == "__main__":
    main()
