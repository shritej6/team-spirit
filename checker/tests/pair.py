"""One machine of a group, for the checker's own tests. The test starts one for each machine.

usage: pair.py sender | receiver | forgetful      teleportation: machine 0, then 1
       pair.py fair | tilted [fault]              a coin each, asked at the same time
       pair.py thief | lost | idle                break a rule, and wait for ever

The fair coin gives 1 half of the time, the tilted one with (2 - sqrt 2)/4. `fair` is
machine 0. It hears the other's result and gives the verdict: fail when only the tilted
coin shows 1.
Faults: `two` lets `tilted` give a verdict too, always pass, after it tells its result.
`mute` leaves out the verdict. `slow` makes `tilted` ask late.
`forgetful` leaves out one correction. `thief` uses a qubit that it gave away. `lost`
sends to a machine that does not exist.
"""
import sys
import time

from teleport import ask, gates, say


def measure(qubit):
    return ask("MEASURE", qubit=qubit)["value"]


def sender():
    ask("RESET", qubits=3, shared=True)
    gates("H-0 T-0 H-1 CX-1-2")
    ask("GIVE", qubit=2, to=1)
    gates("CX-0-1 H-0")
    ask("SEND", to=1, text=f"{measure(0)}{measure(1)}")


def receiver(right=True):
    """Corrects the qubit with the two bits that came. Without `right` it forgets one correction."""
    ask("RESET", qubits=0, shared=True)
    z, x = ask("RECEIVE")["text"]
    if x == "1":
        gates("X-2")
    if z == "1" and right:
        gates("Z-2")
    gates("Z-2 S-2 T-2 H-2")
    say("fail" if measure(2) else "pass")


def tilted():
    ask("RESET", qubits=1)
    gates("H-0 T-0 H-0")
    if "slow" in sys.argv:
        time.sleep(0.5)
    mine = measure(0)
    if "two" in sys.argv:
        ask("SEND", to=0, text=str(mine))
        say("pass")
    ask("SEND", to=0, text=str(mine))


def fair():
    ask("RESET", qubits=1)
    gates("H-0")
    mine = measure(0)
    other = ask("RECEIVE")["text"] == "1"
    if "mute" not in sys.argv:
        say("fail" if other and not mine else "pass")


def thief():
    ask("RESET", qubits=2, shared=True)
    ask("GIVE", qubit=1, to=1)
    gates("X-1")
    say("pass")


def lost():
    ask("SEND", to=2, text="hello")
    say("pass")


{"sender": sender, "receiver": receiver, "forgetful": lambda: receiver(False), "fair": fair,
 "tilted": tilted, "thief": thief, "lost": lost, "idle": lambda: ask("RECEIVE")}[sys.argv[1]]()
