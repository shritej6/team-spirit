"""One change over several machines, as a model that is searched to the end.

The model has the cluster's log, two servers, the saves in the shared pool, and every
message that was ever sent. A message can arrive late, twice or never. Any leader, old or
new, can propose at any time: a proposal needs only the state of the log, so the search
tries it in every state. A frozen server is a server that takes no step for some time.
The log itself is taken as correct (Raft), and so is the pool.
Not in the model: packets inside the group, disks apart from "let go", room on a server, a
copy whose hold fails, and two changes at once.

Each rule of the design is a field of `Rules`. Turn one off and the search must find a
broken promise, or the rule is not needed. The promises and the search are in
change_search.py.
"""
from dataclasses import dataclass
from typing import NamedTuple


@dataclass(frozen=True)
class Rules:
    """What the design asks for. All on is the design."""

    one_decision: bool = True  # one log entry decides for all members
    let_go: bool = True  # safe means saved AND the old program is gone
    membership: bool = True  # commit names the members that the caller saw
    contacts_first: bool = True  # a copy's save says which strangers it called
    locked: bool = True  # no customer request wakes a held member
    hold_named: bool = True  # a report names the hold that it is about
    ticket: bool = True  # a winner asks the log before its first instruction
    token: bool = True  # the ticket names one paused program, not only a server
    turn: bool = True  # the ticket names the placement that it is for
    change_named: bool = True  # the ticket names its change
    token_kept: bool = True  # a restarted worker knows the token of a program it finds
    whole_save: bool = True  # half a save that lost its server is a lost memory, not a hold
    takeover: bool = True  # a silent server without a ticket is replaced
    takeover_after_abort: bool = True  # also when the change was cancelled
    takeover_opening: bool = True  # only for a member that the log released
    takeover_before_ticket: bool = True  # never after the ticket
    abort_waits: bool = True  # a hold under way is finished before its machine goes on
    limit: bool = True  # the leader cancels when the caller is gone
    end_without_copies: bool = True  # a copy on a dead server does not keep the change open
    lost_copy: bool = True  # a copy that lost its memory cancels the change
    fresh_start: bool = True  # a started server reads the log of now before it acts
    in_force: bool = True  # a confirmation is about the kernel maps, not about the log read
    all_confirm: bool = True  # done waits for every server


@dataclass(frozen=True)
class World:
    """What can happen, and how often."""

    home: tuple  # the server of each machine
    begun: int  # bits of the machines named at the start
    stranger: int | None = None  # a machine that a copy may call
    losses: int = 1  # power losses of a server
    restarts: int = 1  # restarts of a worker program
    suspicions: int = 1  # takeovers from a server that lives
    failures: int = 0  # holds that the worker calls off
    routes: bool = False  # follow the routes in the kernel, for the word "done"
    window: str = ""  # lose a server only in window "A" or "B", and then no memory may be lost


class Member(NamedTuple):
    """One machine in the log."""

    old: str  # R runs, H hold asked, P half saved, K saved, S safe, A called off, L runs again
    new: str  # its copy: - none, R runs, H, K, S, X to be removed, G gone
    won: str  # the released side: '' none, o old, n new
    on: int
    turn: int
    by: object  # the token of the ticket
    hold: object = 0  # which hold of the original its save is from


class Log(NamedTuple):
    phase: str  # open, closing, committed, aborted, endC, endA
    members: int
    machines: tuple
    routes: int  # goes up each time a machine is placed
    called: bool  # a stranger was called, and is no member


class Server(NamedTuple):
    up: bool
    seen: tuple  # what `sight` gave when it last read the log
    force: int  # the routes in the kernel maps, -1 after a start
    vms: tuple  # of each machine: (old, new, winner)


class State(NamedTuple):
    log: Log
    servers: tuple
    sent: frozenset
    called: int  # bits of the copies that called the stranger
    ran: tuple  # how often each winner was resumed from its save
    ran_on: int  # bits of machines that ran after their save
    hurt: int  # bits of winners whose server lost power after they asked
    wrong: str
    left: tuple  # losses, restarts, suspicions, failures


STOPPED = "stopped"  # a server whose worker program was stopped by the test
NO_VMS = ("-", "-", None)
RUNS = ("r", "c")


def put(items, at, item):
    return items[:at] + (item,) + items[at + 1:]


def machine(log, at, **new):
    return log._replace(machines=put(log.machines, at, log.machines[at]._replace(**new)))


def members(log):
    return [at for at in range(len(log.machines)) if log.members >> at & 1]


def start(world, rules):
    machines = tuple(
        Member("H" if world.begun >> at & 1 else "R", "-", "", home, 0, None)
        for at, home in enumerate(world.home)
    )
    log = Log("open", world.begun, machines, 0, False)
    servers = tuple(
        Server(True, sight(log, at, world), 0,
               tuple(("r", "-", None) if home == at else NO_VMS for home in world.home))
        for at in (0, 1)
    )
    sent = set()
    if not rules.hold_named:  # late reports of an earlier hold of machine 0
        sent |= {("saved", 0, 0), ("gone", 0)}
    if not rules.change_named:  # a late ticket of an earlier change
        sent.add(("open", 0, world.home[0], (world.home[0], "earlier"), 1))
    count = len(machines)
    return State(log, servers, frozenset(sent), 0, (0,) * count, 0, 0, "",
                 (world.losses, world.restarts, world.suspicions, world.failures))


def sight(log, server, world):
    """The part of the log that this server acts on. The rest would only make more states."""
    far = Member("-", "-", "", 0, 0, None)
    near = []
    for at, member in enumerate(log.machines):
        old, new = member[:2] if world.home[at] == server else ("-", "-")
        mine = member.won and member.on == server
        far = far._replace(hold=member.hold)
        near.append(Member(old, new, *member[2:]) if mine else far._replace(old=old, new=new, on=-1))
    return tuple(near), log.routes if world.routes else 0


def dead(message, log, rules):
    """Whether this message can never change the log again: then the search forgets it."""
    kind = message[0]
    if kind == "commit":
        return log.phase != "open"
    if kind in ("wanted", "routes", "runs"):
        return kind == "wanted" and log.phase != "open"
    member = log.machines[message[1]]
    return {"saved": member.old not in "RH", "gone": member.old not in "RHKA", "half": member.old not in "RH", "stays": member.old not in "HK",
            "copy saved": member.new not in "-RH", "copy gone": member.new not in "-RHKX",
            "copy lost": log.phase not in ("open", "closing"),
            "open": rules.turn and len(message) > 3 and message[-1] < member.turn}[kind]


# The log: what follows an entry, in the same step on every control node.

def released(log, at, side):
    member = log.machines[at]
    log = machine(log, at, won=side, turn=member.turn + 1, by=None)
    return log._replace(routes=log.routes + 1)


def settle(log, rules):
    """Decides when all saves are safe, and lets the machines of a cancelled change go on."""
    inside = members(log)
    both = [at for at in inside if log.machines[at].old == log.machines[at].new == "S"]
    if log.phase == "closing" and not rules.one_decision:
        for at in both:
            if not log.machines[at].won:
                log = released(log, at, "n")
    if log.phase == "closing" and both == inside and not log.called:
        for at in inside:
            log = released(log, at, "n") if rules.one_decision else log
            log = machine(log, at, new="G")
        return log._replace(phase="committed")
    if log.phase in ("aborted", "endA"):
        for at in inside:
            if log.machines[at].old == "S" and not log.machines[at].won:
                log = released(log, at, "o")
    return log


def aborted(log, rules):
    for at in members(log):
        member = log.machines[at]
        if member.old in "HK" and not rules.abort_waits:
            log = machine(log, at, old="A")
        if member.new not in "-G":
            log = machine(log, at, new="G" if member.new == "S" else "X")
    return settle(log._replace(phase="aborted"), rules)


def caller(state, rules):
    """The caller, who can die at any time: then none of this happens."""
    log = state.log
    inside = members(log)
    if log.phase != "open" or any(log.machines[at].new != "R" for at in inside):
        return
    yield "the caller sends commit", state._replace(sent=state.sent | {("commit", log.members)})


def leader(state, rules, world):
    """What a control node may propose. All of it is allowed again and again."""
    log = state.log
    stranger = world.stranger
    if log.phase == "open":
        for at in members(log):
            if log.machines[at].old == "S" and log.machines[at].new == "-":
                yield f"copy {at}", machine(log, at, new="R")
        if ("wanted",) in state.sent and not log.members >> stranger & 1:
            if log.machines[stranger].old == "R":
                joined = machine(log, stranger, old="H")
                yield f"{stranger} joins", joined._replace(members=log.members | 1 << stranger)
    if log.phase in ("open", "closing") and rules.limit:
        yield "abort", aborted(log, rules)
    if not rules.locked and log.phase in ("open", "closing"):
        for at in members(log):
            if log.machines[at].old == "S" and not log.machines[at].won:
                yield f"a request wakes {at}", released(log, at, "o")
    if log.phase == "committed" and all(log.machines[at].by for at in members(log)):
        yield "end", log._replace(phase="endC")
    if log.phase == "aborted":
        gone = "-GX" if rules.end_without_copies else "-G"
        if all(log.machines[at].new in gone for at in members(log)):
            yield "end", log._replace(phase="endA")


def takeovers(state, rules):
    log = state.log
    decided = ("committed", "endC", "aborted", "endA") if rules.takeover_after_abort else ("committed", "endC")
    if not rules.takeover or log.phase not in decided:
        return
    for at in members(log):
        member = log.machines[at]
        down = state.servers[member.on].up is not True  # dead, or stopped by the test
        if not (down or state.left[2]) or member.by and rules.takeover_before_ticket:
            continue
        if not member.won and (rules.takeover_opening or member.old not in "HKA"):
            continue
        left = state.left if down else put(state.left, 2, state.left[2] - 1)
        moved = machine(log, at, on=1 - member.on, won=member.won or "o",
                        turn=member.turn + 1, by=None)
        yield (f"take over {at} from server {member.on}",
               state._replace(log=moved._replace(routes=log.routes + 1), left=left))


def report(log, message, rules):
    """The log after a message of a worker or of the caller."""
    kind, at = message[0], message[1] if len(message) > 1 else None
    if kind == "commit":
        ready = all(log.machines[each].new == "R" for each in members(log))
        if log.phase != "open" or not ready or rules.membership and at != log.members:
            return log
        for each in members(log):
            log = machine(log, each, new="H")
        return log._replace(phase="closing")
    if kind in ("wanted", "routes", "runs"):
        return log
    member = log.machines[at]
    if kind == "saved" and member.old == "H":
        return settle(machine(log, at, old="K" if rules.let_go else "S", hold=message[2]), rules)
    if kind == "gone" and member.old in "KA":
        return settle(machine(log, at, old="S"), rules)
    if kind == "half" and member.old == "H":
        return machine(log, at, old="P")
    if kind == "stays" and member.old in "HK":
        return machine(log, at, old="L")
    if kind == "copy saved" and member.new == "H":
        log = machine(log, at, new="K" if rules.let_go else "S")
        return settle(log._replace(called=log.called or message[2]), rules)
    if kind == "copy gone" and member.new in "KX":
        return settle(machine(log, at, new="S" if member.new == "K" else "G"), rules)
    if kind == "copy lost" and log.phase in ("open", "closing"):
        return aborted(log, rules)
    if kind == "open" and member.won and not member.by and member.on == message[2]:
        if message[4] == member.turn or not rules.turn:
            return machine(log, at, by=message[3])
    return log


# The workers.

class Hand:
    """One server at work in one state: makes the next states."""

    def __init__(self, state, server, rules, world):
        self.state, self.at, self.rules, self.world = state, server, rules, world
        self.server = state.servers[server]

    def next(self, machine_at, vms, sent=(), **more):
        server = self.server._replace(vms=put(self.server.vms, machine_at, vms))
        return self.state._replace(
            servers=put(self.state.servers, self.at, server), sent=self.state.sent | set(sent), **more)

    def steps(self):
        log = self.state.log
        now = sight(log, self.at, self.world)
        if self.server.seen != now:
            sent = self.state.sent
            if self.world.routes and not self.rules.in_force:
                sent |= {("routes", self.at, log.routes)}
            yield (f"server {self.at} reads the log", self.state._replace(sent=sent, servers=put(
                self.state.servers, self.at, self.server._replace(seen=now))))
        known, routes = self.server.seen
        if self.world.routes and self.server.force != routes:
            yield (f"server {self.at} puts its routes in force", self.state._replace(
                sent=self.state.sent | {("routes", self.at, routes)},
                servers=put(self.state.servers, self.at, self.server._replace(force=routes))))
        for at, member in enumerate(known):
            if self.world.home[at] == self.at:
                yield from self.original(at, member)
                yield from self.copy(at, member)
            yield from self.winner(at, member)

    def original(self, at, member):
        vm, copy, winner = self.server.vms[at]
        failures, bit = self.state.left[3], 1 << at
        hold = int(bool(self.state.ran_on & bit))  # the second hold is not the first
        same = member.hold == hold or not self.rules.hold_named
        if vm == "r" and member.old == "H":
            yield f"{at} is paused and saved", self.next(at, ("h", copy, winner), [("saved", at, hold)])
        if vm == "r" and member.old == "K" or vm == "h" and member.old == "K" and not same:  # it ran on after its save
            yield f"{at} says that it stays", self.next(at, (vm, copy, winner), [("stays", at)])
        if vm == "h" and member.old in "HK" and failures:
            yield (f"the hold of {at} fails", self.next(
                at, ("r", copy, winner), [("stays", at)], ran_on=self.state.ran_on | bit,
                left=put(self.state.left, 3, failures - 1)))
        if vm in "h-" and member.old == "K" and same:
            yield f"{at} is let go", self.next(at, ("-", copy, winner), [("gone", at)])
        if vm == "h" and member.old in "AL":
            yield (f"{at} runs on", self.next(
                at, ("r", copy, winner), ran_on=self.state.ran_on | bit))
        if vm == "-" and member.old == "H":  # its memory is lost
            said = "stays" if self.rules.whole_save else "half"
            yield f"{at} finds half a save and says: {said}", self.next(at, (vm, copy, winner), [(said, at)])
        if vm == "-" and member.old in "RLA" and not winner:
            wrong = "memory was lost in a window" if self.world.window and at in members(self.state.log) else ""
            yield (f"{at} starts from its disk", self.next(
                at, ("r", copy, winner), wrong=self.state.wrong or wrong))

    def copy(self, at, member):
        old, vm, winner = self.server.vms[at]
        stranger = self.world.stranger
        calls = self.state.called >> at & 1
        if vm == "-" and member.new == "R":
            yield f"copy {at} starts", self.next(at, (old, "r", winner))
        if vm == "lost" and member.new in "RH":
            if self.rules.lost_copy:
                yield f"copy {at} is lost", self.next(at, (old, vm, winner), [("copy lost", at)])
            else:
                yield f"copy {at} starts from its disk", self.next(at, (old, "cold", winner))
        if vm in ("r", "cold") and stranger is not None and not calls:
            if not self.state.log.members >> stranger & 1:
                yield (f"copy {at} calls {stranger}, dropped and noted",
                       self.next(at, (old, vm, winner), called=self.state.called | 1 << at))
        if vm in ("r", "cold") and calls and ("wanted",) not in self.state.sent:
            yield f"server {self.at} reports the call", self.next(at, (old, vm, winner), [("wanted",)])
        if vm in ("r", "cold") and member.new == "H":
            log = self.state.log
            strange = bool(self.rules.contacts_first and calls and not log.members >> stranger & 1)
            wrong = self.state.wrong or ("memory of a copy was lost" if vm == "cold" else "")
            yield (f"copy {at} is paused and saved", self.next(
                at, (old, "h", winner), [("copy saved", at, strange)], wrong=wrong))
        if vm in ("h", "gone", "lost") and member.new == "K" or vm != "gone" and member.new == "X":
            yield f"copy {at} is let go", self.next(at, (old, "gone", winner), [("copy gone", at)])

    def winner(self, at, member):
        old, copy, vm = self.server.vms[at]
        mine = member.won and member.on == self.at
        if not mine or vm and vm[0] == "p" and (
                member.turn != vm[2] or member.by not in (None, vm[1])):
            if vm and vm[0] == "p":
                yield f"server {self.at} gives up its paused {at}", self.next(at, (old, copy, None))
            return
        # A name that this server never gives twice: a new one needs a new placement or a restart.
        name = (self.at, member.turn, *self.state.left[:2]) if self.rules.token else (self.at,)
        if vm is None and member.by in (None, name):
            if not self.rules.ticket:
                yield self.resumed(at, (old, copy, ("r", name, member.turn)), member)
                return
            asks = ("open", at, self.at, name, member.turn)
            yield (f"server {self.at} takes {at} paused and asks for its ticket",
                   self.next(at, (old, copy, ("p", name, member.turn)), [asks]))
        if vm is None and member.by not in (None, name):
            wrong = "" if self.state.hurt >> at & 1 and not self.world.window else "memory was lost with no server lost"
            yield (f"server {self.at} starts {at} from its disk", self.next(
                at, (old, copy, ("c", None, member.turn)), [("runs", at)],
                wrong=self.state.wrong or wrong))
        if vm and vm[0] == "p" and member.by == vm[1]:
            yield self.resumed(at, (old, copy, ("r", vm[1], member.turn)), member)

    def resumed(self, at, vms, member):
        ran = put(self.state.ran, at, self.state.ran[at] + 1)
        return (f"server {self.at} resumes {at} from its save",
                self.next(at, vms, [("runs", at)], ran=ran))


def power_loss(state, at):
    server = state.servers[at]
    hurt = state.hurt
    for which in range(len(server.vms)):
        by = state.log.machines[which].by
        if by and by[0] == at or any(each[:3] == ("open", which, at) for each in state.sent):
            hurt |= 1 << which
    vms = tuple(("-", "lost" if copy in ("r", "h", "cold") else copy, None)
                for _, copy, _ in server.vms)
    dead = server._replace(up=False, vms=vms, force=-1)
    left = put(state.left, 0, state.left[0] - 1)
    return state._replace(servers=put(state.servers, at, dead), left=left, hurt=hurt)


def program_restart(state, at, rules):
    """The worker program starts again. The machines on its server live on."""
    server = state.servers[at]
    if not rules.token_kept:  # it finds paused programs and cannot tell which they are
        server = server._replace(vms=tuple(
            (old, copy, None if vm and vm[0] == "p" else vm) for old, copy, vm in server.vms))
    return state._replace(servers=put(state.servers, at, server),
                          left=put(state.left, 1, state.left[1] - 1))


def stoppable(state, at, world):
    """Window B begins: the copies here are safe, and nothing is decided."""
    here = [which for which in members(state.log) if world.home[which] == at]
    return state.left[0] and here and state.log.phase == "closing" and all(
        state.log.machines[which].new == "S" for which in here)


def in_window(state, at, world):
    """Whether the test takes this server away now."""
    log = state.log
    if world.window == "A":
        return (log.phase == "open" and not any(each[0] == "commit" for each in state.sent)
                and all(log.machines[which].old == "S" for which in members(log)))
    if world.window == "B":
        return log.phase == "committed" and state.servers[at].up == STOPPED
    return True


def faults(state, rules, world):
    for at, server in enumerate(state.servers):
        if server.up == STOPPED:
            yield f"worker {at} goes on", state._replace(
                servers=put(state.servers, at, server._replace(up=True)))
        if not server.up:
            seen = sight(state.log, at, world)
            if not rules.fresh_start:  # a control node that lags behind shows it the past
                seen = tuple(each._replace(old="R", new="-", won="", on=-1) for each in seen[0]), 0
            yield f"server {at} starts again", state._replace(
                servers=put(state.servers, at, server._replace(up=True, seen=seen)))
            continue
        if world.window == "B" and server.up is True and stoppable(state, at, world):
            yield f"worker {at} is stopped", state._replace(
                servers=put(state.servers, at, server._replace(up=STOPPED)))
        if state.left[0] and state.servers[1 - at].up and in_window(state, at, world):
            yield f"server {at} loses power", power_loss(state, at)
        if state.left[1]:
            after = program_restart(state, at, rules)
            if after.servers != state.servers:
                yield f"worker {at} starts again", after


def steps(state, rules, world):
    yield from caller(state, rules)
    for name, log in leader(state, rules, world):
        yield name, state._replace(log=log)
    yield from takeovers(state, rules)
    for message in state.sent:
        log = report(state.log, message, rules)
        if log != state.log:
            wrong = state.wrong
            if message[0] == "commit" and message[1] != state.log.members:
                wrong = wrong or "a member was committed that the caller never saw"
            yield f"the log takes {message}", state._replace(log=log, wrong=wrong)
    for at in (0, 1):
        if state.servers[at].up is True:
            yield from Hand(state, at, rules, world).steps()
    yield from faults(state, rules, world)
