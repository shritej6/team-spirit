"""The missions that the app can start or show, with the words that the page says about them.

A mission is one program under test. The words are for a person who sees it for the first time."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Program:
    """One mission. `folder` is its folder in demo/, and `argument` is what its program is started with."""
    title: str
    question: str
    folder: str
    argument: str = ""
    exact: str = ""  # the failure rate that the theory gives, if it is known
    caution: str = ""  # what a person could misread in the numbers
    machine: str = "a running machine"  # what is copied, in the words of a replay
    each: str = "Each new dot is a copy of it, with other random answers."  # what is different in each copy
    because: str = ""  # why a future of it fails
    draw: str = "These errors happen:"
    events: dict[str, str] = field(default_factory=dict)  # the name of a model of one error: what the error is
    futures: int = 1000  # how many to run, unless a person says otherwise
    steps: bool = False  # each future kills the work before one step, and one kills nothing
    means: dict[str, str] = field(default_factory=dict)  # a part of a program's note: the same in plain words
    fewer: str = ""  # why this version has fewer steps than the one before
    look: dict[str, str] = field(default_factory=dict)  # a question for a failed machine: the command that answers it
    recorded: bool = False  # a test script runs it, so the app only shows its runs
    main: bool = False  # part of the main story. The page lists the others as more examples


# Questions for a failed machine, with the commands that answer them. DIED is another thing:
# the plain words for a part of a note.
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
PAY = {"request_lost": "The customer's request was lost", "answer_lost": "The shop's answer was lost",
       "killed": "The payment service was killed just after it took the money"}
# What a replay says: which machine is copied, and what is different in each copy.
SERVER = {"machine": "a running web server, with customers connected",
          "each": "Each new dot is a copy of it. In each copy we kill the upgrade at a different step."}
DECODER = "a running machine with NVIDIA's decoder"
SHOP = {"machine": "a running machine with an online shop and its payment service",
        "each": "Each new dot is a copy of it. In each copy, other messages get lost, or the service is killed."}
ASSUMED = "The chances of these faults are assumed."
LOOK_PAY = {
    "What were the customers told?": "cat /log",
    "What is in the shop's database?": "python3 -c \"import glob, sqlite3; "
        "[print(receipt, 'paid', cents / 100, 'dollars') for receipt, cents in "
        "sqlite3.connect(glob.glob('/var/shop-*/shop.db')[0]).execute('SELECT * FROM payments')]\"",
}
# The versions of one program, oldest first. Each can be compared with the last, which has the
# whole fix.
VERSIONS = (("upgrade-before", "upgrade-now"), ("pay-before", "pay-usual", "pay-now"))
# By the name that begins the name of each run. ./run demo shows them in this order.
PROGRAMS = {
    "upgrade-before": Program(
        "Safe upgrade, before the fix",
        "A web server gets quantum-safe encryption while customers are connected. What if the upgrade is killed halfway?",
        "upgrade", "before", main=True, steps=True, means=DIED, look=UPGRADE, **SERVER),
    "upgrade-now": Program(
        "Safe upgrade, after the fix",
        "The same upgrade with our fix, killed at every step again. Is any customer cut off?",
        "upgrade", "now", main=True, steps=True, means=DIED, look=UPGRADE, **SERVER,
        fewer="The fixed upgrade calls once into each nginx process. The older one did it step by step, and left nginx halfway."),
    "vote": Program(
        "Rare memory errors", "60 bits are each kept three times. How often do two copies of a bit flip?", "vote",
        exact="0.000179864", draw="Stored copies that flip:",
        because="Two of the three copies of one bit flipped, so the majority was wrong.",
        machine="a running machine that keeps 60 bits in memory", each="Each new dot is a copy of it. In each copy, other bits flip.", look=SAID | LOOK_BOTH),
    "nvidia": Program(
        "A known fault in NVIDIA's decoder", "How often does an old shot spoil the next correction?", "nvidia",
        because="What was left of the first shot changed the correction of the second."
                " A fresh decoder corrects the same shot differently.",
        machine=DECODER, each="Each new dot is a copy of it. In each copy, other errors hit the quantum data.", recorded=True),
    "chip": Program(
        "Recorded data from Google's quantum chip",
        "Results of a real chip are played back, each in its own copy."
        " How often does NVIDIA's decoder give a wrong correction?", "chip",
        draw="Played back: recorded result number",
        because="The decoder's answer is not what the chip's own record says happened.",
        machine=DECODER, each="Each new dot is a copy of it, which plays back another result of the real chip.", recorded=True),
    "teleport": Program(
        "Teleportation", "Does the state arrive right, whatever the qubits are measured as?",
        "teleport", "right", exact="0", look=SAID | LOOK_BOTH),
    "teleport-bug": Program(
        "Teleportation with a bug", "One correction is left out. How often is the state wrong?",
        "teleport", "wrong", exact="1/4",
        because="This result needed the correction that was left out, so the state arrived wrong.",
        look=SAID | LOOK_BOTH),
    "pay-before": Program(
        "Online payment, no fix", "Three customers pay. Messages get lost, and the service can be killed. Is anyone charged twice?",
        "pay", "before", exact="0.032608954824", futures=150, events=PAY, look=LOOK_PAY, **SHOP,
        caution=f"Most failed futures are rare. {ASSUMED}"),
    "pay-usual": Program(
        "Online payment, the usual fix", "Each order has a receipt number, so nobody pays twice. Is that enough?",
        "pay", "usual", exact="0.0000243096318061", futures=150, events=PAY, look=LOOK_PAY, **SHOP,
        caution=f"Most failed futures are rare. {ASSUMED}"),
    "pay-now": Program(
        "Online payment, the full fix", "A customer without an answer now hears \"not known yet\", and never \"failed\".",
        "pay", "now", exact="0", futures=150, events=PAY, look=LOOK_PAY, **SHOP, caution=ASSUMED),
}
