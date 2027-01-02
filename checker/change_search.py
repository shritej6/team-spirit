"""Searches every state of change_model.py and checks the promises of a change.

    python3 -m checker.change_search           # all worlds, then each rule turned off
"""
import sys
import time
from collections import deque
from dataclasses import dataclass, replace

from checker.change_model import RUNS, dead, members, start, steps
from checker.change_rules import Rules, World


@dataclass(frozen=True)
class Result:
    broken: str  # the promise that broke, or nothing
    states: int
    trace: tuple = ()


def lives(state, at):
    """How many programs run as machine `at` with its real address."""
    return sum((old == "r") + bool(winner and winner[0] in RUNS)
               for old, _, winner in (server.vms[at] for server in state.servers))


def says_done(state, rules):
    """Whether the command may say "done" now."""
    log = state.log
    if log.phase not in ("committed", "endC"):
        return False
    up = [at for at in (0, 1) if rules.all_confirm or at == log.machines[0].on]
    return (all(log.machines[at].by and ("runs", at) in state.sent for at in members(log))
            and all(("routes", at, log.routes) in state.sent for at in up))


def broken(state, rules, world):
    """The first promise that this state breaks."""
    if state.wrong:
        return state.wrong
    log = state.log
    if any(lives(state, at) > 1 for at in range(len(log.machines))):
        return "two lives"
    if any(count > 1 for count in state.ran):
        return "a saved state ran twice"
    sides = {log.machines[at].won for at in members(log)} - {""}
    if len(sides) > 1 or "n" in sides and log.phase in ("aborted", "endA"):
        return "a mix of old and new"
    for at in members(log):
        member = log.machines[at]  # its save is from hold 0, and it ran after that hold
        if member.won and not member.hold and state.ran_on >> at & 1:
            return "a machine forgot what it did after its save"
    if log.phase == "committed" and state.called and strangers(state):
        return "a machine that a copy called was forgotten"
    if world.routes and says_done(state, rules):
        for server in state.servers:
            if server.up and server.force not in (-1, log.routes):
                return "done was said before it was in force everywhere"
    return ""


def strangers(state):
    return len(members(state.log)) < len(state.log.machines)


def finished(state, world):
    """The change is over, and each of its machines goes on: it has its ticket, or it never
    stopped, or its server is down with the only part of its memory."""
    log = state.log
    return log.phase in ("endC", "endA") and all(
        member.by or not member.won and (
            member.old in "RL" or state.servers[world.home[at]].up is not True)
        for at, member in enumerate(log.machines) if log.members >> at & 1)


def trace_of(state, came):
    names = []
    while came[state]:
        name, state = came[state]
        names.append(name)
    return tuple(reversed(names))


def search(world, rules=Rules(), most=3_000_000):
    """Every state, nearest first, so that the trace of a broken promise is a shortest one."""
    first = start(world, rules)
    came, queue, back = {first: None}, deque([first]), {}
    while queue:
        state = queue.popleft()
        why = broken(state, rules, world)
        if why:
            return Result(why, len(came), trace_of(state, came))
        for name, after in steps(state, rules, world):
            after = after._replace(sent=frozenset(
                each for each in after.sent if not dead(each, after.log, rules)))
            if not name.endswith(("again", "goes on")):  # nobody promises that a server returns
                back.setdefault(after, []).append(state)
            if after not in came:
                came[after] = (name, state)
                queue.append(after)
        if len(came) > most:
            raise MemoryError(f"more than {most} states")
    return stuck(came, back, world)


def stuck(came, back, world):
    """A state from which the change cannot end, unless a dead server returns."""
    can = {state for state in came if finished(state, world)}
    queue = deque(can)
    while queue:
        for before in back.get(queue.popleft(), ()):
            if before not in can:
                can.add(before)
                queue.append(before)
    for state in came:  # in the order found: nearest first
        if state not in can:
            return Result("the change can never end", len(came), trace_of(state, came))
    return Result("", len(came))


# Small worlds in which a change is searched to the end. Together they hold every fault.
WORLDS = {
    "one machine, all faults": World((0,), 1, losses=1, restarts=1, suspicions=2),
    "one machine, its routes": World((0,), 1, losses=1, restarts=0, suspicions=1, routes=True),
    "two machines, a hold that fails": World((0, 1), 3, losses=0, restarts=0, suspicions=0, failures=1),
    "two machines, a server lost": World((0, 1), 3, losses=1, restarts=0, suspicions=0),
    "one machine calls another": World((0, 1), 1, 1, losses=1, restarts=0, suspicions=0),
    "three machines on two servers": World((0, 1, 0), 7, losses=0, restarts=0, suspicions=0),
    "two machines, tries that fail": World((0, 1), 3, losses=0, restarts=0, suspicions=0, refusals=3),
    "window A": World((0, 1), 3, window="A", suspicions=0),
    "window B": World((0, 1), 3, window="B"),
}

# For each rule of the design: the world that needs it, and the promise that breaks without it.
TWO_LIVES = "two lives"
NO_END = "the change can never end"
LOST = "memory was lost with no server lost"
NEEDED = {
    "one_decision": ("one machine calls another", "a mix of old and new"),
    "let_go": ("two machines, a hold that fails", "a machine forgot what it did after its save"),
    "membership": ("one machine calls another", "a member was committed that the caller never saw"),
    "contacts_first": ("one machine calls another", "a machine that a copy called was forgotten"),
    "locked": ("one machine, all faults", TWO_LIVES),
    "hold_named": ("one machine, all faults", TWO_LIVES),
    "ticket": ("one machine, all faults", TWO_LIVES),
    "token": ("one machine, all faults", "a saved state ran twice"),
    "turn": ("one machine, all faults", LOST),
    "change_named": ("one machine, all faults", LOST),
    "token_kept": ("one machine, all faults", LOST),
    "whole_save": ("two machines, a server lost", NO_END),
    "takeover": ("window A", NO_END),
    "takeover_after_abort": ("window A", NO_END),
    "takeover_opening": ("one machine, all faults", TWO_LIVES),
    "takeover_before_ticket": ("one machine, all faults", TWO_LIVES),
    "abort_waits": ("one machine, all faults", TWO_LIVES),
    "limit": ("one machine, all faults", NO_END),
    "end_without_copies": ("window A", NO_END),
    "start_again": ("two machines, tries that fail", NO_END),
    "clean_again": ("two machines, tries that fail", NO_END),
    "lost_copy": ("window A", "memory of a copy was lost"),
    "fresh_start": ("one machine, all faults", TWO_LIVES),
    "in_force": ("one machine, its routes", "done was said before it was in force everywhere"),
    "all_confirm": ("one machine, its routes", "done was said before it was in force everywhere"),
}


def without(rule):
    """The design with one rule turned off, searched in the world that needs the rule."""
    return search(WORLDS[NEEDED[rule][0]], replace(Rules(), **{rule: False}))


def main():
    wrong = 0
    for name, world in WORLDS.items():
        began = time.monotonic()
        result = search(world)
        wrong += bool(result.broken)
        print(f"{name}: {result.broken or 'holds'}, {result.states} states, "
              f"{time.monotonic() - began:.1f} s", *result.trace, sep="\n    ", flush=True)
    for rule, (_, promise) in NEEDED.items():
        result = without(rule)
        wrong += result.broken != promise
        print(f"without {rule}: {result.broken or 'NOT BROKEN'}, {result.states} states",
              *result.trace, sep="\n    ", flush=True)
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
