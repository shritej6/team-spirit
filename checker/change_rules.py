"""The rules of the design, each of which can be turned off, and the worlds to search."""
from dataclasses import dataclass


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
    start_again: bool = True  # a winner whose start failed is tried again, without an end
    clean_again: bool = True  # so is a copy that could not be let go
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
    refusals: int = 0  # starts of a winner, or clean-ups of a copy, that fail on a server that lives
    routes: bool = False  # follow the routes in the kernel, for the word "done"
    window: str = ""  # lose a server only in window "A" or "B", and then no memory may be lost
