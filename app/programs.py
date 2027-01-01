"""The missions that the app can start or show, in words for somebody who sees them first."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Program:
    title: str
    question: str
    folder: str
    argument: str = ""
    exact: str = ""  # the failure rate known from the theory
    because: str = ""  # why a future of it fails
    draw: str = "These errors happen:"
    steps: bool = False  # each future is one step at which the work is killed
    means: dict[str, str] = field(default_factory=dict)  # part of a program's note: the same in plain words
    look: dict[str, str] = field(default_factory=dict)  # what to see in a failed machine
    recorded: bool = False  # a test script runs it, so the app only shows its runs


SAID = {"What did the program report?": "cat /log"}
LOOK_BOTH = {"What still runs here?": "ps", "How long has it been running?": "uptime"}
DIED = {"no process": "nginx's main process died, so the upgrade can never be finished."}
UPGRADE = {
    "Is nginx's main process alive?":
        "p=$(cat /run/nginx.pid); kill -0 $p 2>/dev/null && echo \"Yes, process $p.\" || echo \"No. Process $p is gone.\"",
    "Does a customer get the page?":
        "timeout 5 python3 -c \"import ssl, urllib.request as u; "
        "print(u.urlopen('https://127.0.0.1', context=ssl._create_unverified_context(), timeout=3).read().decode().strip())\" 2>&1 | tail -1",
    "What is left of nginx?": "ps -C nginx -o pid,args || echo 'nothing'",
}
PROGRAMS = {
    "upgrade-before": Program(
        "Safe upgrade, before the fix",
        "A web server gets quantum-safe encryption while customers are connected. What if the upgrade is killed halfway?",
        "upgrade", "before", steps=True, means=DIED, look=UPGRADE),
    "upgrade-now": Program(
        "Safe upgrade, after the fix",
        "The same upgrade with our fix, killed at every step again. Is any customer cut off?",
        "upgrade", "now", steps=True, means=DIED, look=UPGRADE),
    "vote": Program(
        "Rare memory errors", "60 bits are each kept three times. How often do two copies of a bit flip?", "vote",
        exact="0.000179864", draw="Stored copies that flip:",
        because="Two of the three copies of one bit flipped, so the majority was wrong.", look=SAID | LOOK_BOTH),
    "teleport": Program(
        "Teleportation", "Does the state arrive right, whatever the qubits are measured as?",
        "teleport", "right", exact="0", look=SAID | LOOK_BOTH),
    "teleport-bug": Program(
        "Teleportation with a bug", "One correction is left out. How often is the state wrong?",
        "teleport", "wrong", exact="1/4",
        because="This result needed the correction that was left out, so the state arrived wrong.",
        look=SAID | LOOK_BOTH),
    "nvidia": Program(
        "A known fault in NVIDIA's decoder", "How often does an old shot spoil the next correction?", "nvidia",
        because="What was left of the first shot changed the correction of the second."
                " A fresh decoder corrects the same shot differently.", recorded=True),
    "chip": Program(
        "Recorded data from Google's quantum chip",
        "Results of a real chip are played back, each in its own copy."
        " How often does NVIDIA's decoder give a wrong correction?", "chip",
        draw="Played back: recorded result number",
        because="The decoder's answer is not what the chip's own record says happened.", recorded=True),
}
