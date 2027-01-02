"""python3 -m engine explore|report|convergence|export|clear"""

# The commands of the engine. `explore` runs the futures of a machine, and goes on with a
# run that was stopped. `report`, `convergence` and `export` only read the ledger. `clear`
# removes what a run left in Virtax. The line above is also the text of --help.
# Exit codes: 0 done, 1 Virtax failed, 2 could not begin, 130 stopped by a person.

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import sys
from fractions import Fraction
from pathlib import Path

from .cluster import SAVING, Cluster, ClusterError, Late
from .conductor import Conductor
from .convergence import convergence
from .draws import load
from .ledger import Ledger
from .limits import Limits
from .lock import alone
from .records import Unusable
from .server import SOCKET, Server, remove_stale


def summary(ledger: Ledger) -> dict[str, object]:
    """The result: the failure rate is from F to F + U. The fractions are exact, and the two
    rates are the same numbers rounded."""
    totals = ledger.totals()
    least, most = totals.failed, totals.failed + totals.unknown
    return {
        "failure_rate_at_least": float(least), "failure_rate_at_most": float(most),
        "failed": str(totals.failed), "passed": str(totals.passed),
        "unknown": str(totals.unknown), "worlds": totals.counts,
        "stopped": ledger.last_stop(),
    }


def cluster_of(options: argparse.Namespace) -> Cluster:
    """The cluster, with names that come from the full path of the ledger. So the next
    engine on this ledger finds the machines and points of the one before."""
    run = hashlib.sha256(str(options.ledger.resolve()).encode()).hexdigest()[:8]
    return Cluster(run, options.vx, getattr(options, "save_seconds", SAVING))


def explore(options: argparse.Namespace) -> None:
    """Begins a run or goes on with it. The lock comes before the ledger is opened, so that
    a second engine changes nothing in it."""
    if not options.machine and not options.ledger.exists():
        raise Unusable(f"there is no ledger {options.ledger} to go on with: name a --machine to begin")
    with alone(options.ledger):
        ledger = Ledger(options.ledger)
        _begin(ledger, options)
        _explore(ledger, options)


def _begin(ledger: Ledger, options: argparse.Namespace) -> None:
    """Writes the named machines as the first world. When the ledger has one already, only
    checks that the named machines belong to it."""
    if options.machine and ledger.begin(*options.machine):
        return
    known = ledger.machines()
    if not known:
        raise Unusable(f"{options.ledger} has no machine yet: name a --machine to begin")
    if strangers := [machine for machine in options.machine or () if machine not in known]:
        raise Unusable(f"{options.ledger} did not begin with {', '.join(strangers)}: leave --machine"
                       " out to go on with it, or name another ledger")


def _explore(ledger: Ledger, options: argparse.Namespace) -> None:
    """Runs the worlds and prints the result. When none is left, removes what remains of
    the run in Virtax."""
    cluster = cluster_of(options)
    limits = Limits(options.parallel, options.worlds, options.unknown, options.world_seconds,
                    depth=options.depth, repeat=options.repeat, keep=options.keep_failed,
                    failed=options.most_failed, seconds=options.seconds)
    models = load(options.models) if options.models else {}
    conductor = Conductor(ledger, cluster, models, limits)
    try:
        with Server(options.socket, conductor):
            conductor.explore()
    except Late as late:
        conductor.finish_saves()
        _close(ledger, cluster, late)
        raise
    # A run stopped by a limit keeps its points: it can go on from them.
    try:
        if ledger.over():
            cluster.clear()
    finally:  # the result is complete, also if something of the run could not be removed
        print(json.dumps(summary(ledger), indent=2))


def _close(ledger: Ledger, cluster: Cluster, late: Late) -> None:
    """Ends a run for good after a late save. Its own points use the room that it lacks, so
    they are removed. Without them it cannot go on: what has no verdict stays unknown."""
    try:
        cluster.clear(ledger.machines())
    finally:
        ledger.close_open(str(late))
        print(json.dumps(summary(ledger), indent=2))


def clear(options: argparse.Namespace) -> None:
    """Removes what a run left in Virtax. The engine did not make the first machine, so its
    name does not show that it is part of the run. The ledger says which it was."""
    if not options.ledger.exists():
        _clear(options, set())
        return
    with alone(options.ledger):
        _clear(options, Ledger(options.ledger).machines())


def _clear(options: argparse.Namespace, known: set[str]) -> None:
    cluster_of(options).clear(known)
    remove_stale(options.socket)


def _explore_options(command: argparse.ArgumentParser) -> None:
    command.add_argument("--machine", action="append", help="the machine to start from; not"
                         " needed to go on. Again for each machine of a group: 0, 1, ...")
    command.add_argument("--models", type=Path, help="JSON: each error model's chances")
    command.add_argument("--parallel", type=int, default=4)
    command.add_argument("--worlds", type=int, default=1000)
    command.add_argument("--unknown", type=Fraction, default=Fraction(0),
                         help="stop once no more than this is unknown")
    command.add_argument("--most-failed", type=Fraction,
                         help="start no copy once more than this has failed")
    command.add_argument("--seconds", type=float,
                         help="start no copy after this time; those that run may end")
    command.add_argument("--repeat", type=int, default=0,
                         help="how often each verdict must come again before it counts")
    command.add_argument("--keep-failed", type=int, default=0,
                         help="how many failed worlds keep their machines, to look inside."
                         " They are named kept-...: nothing here removes them."
                         " Each time that this command goes on, it counts anew")
    command.add_argument("--depth", type=int, default=Limits.depth,
                         help="random questions one history may ask")
    command.add_argument("--world-seconds", type=float, default=60.0,
                         help="end a copy that has no verdict and no random question by then,"
                         " also if it says other things")
    command.add_argument("--save-seconds", type=_positive, default=SAVING,
                         help="most seconds for one save. With no room for it in the storage"
                         " pool the whole run then ends, and keeps what it knows")


def _positive(text: str) -> float:
    """A number of seconds above 0. `not >` also refuses `nan`."""
    if not (seconds := float(text)) > 0:
        raise argparse.ArgumentTypeError(f"{text} is not above 0")
    return seconds


def main() -> int:
    parser = argparse.ArgumentParser(prog="engine", description=__doc__)
    commands = parser.add_subparsers(required=True, dest="command")
    for name in ("explore", "report", "convergence", "export", "clear"):
        command = commands.add_parser(name)
        command.add_argument("--ledger", type=Path, required=True)
        if name == "explore":
            _explore_options(command)
        if name in ("explore", "clear"):
            command.add_argument("--vx", default="vx")
            command.add_argument("--socket", type=Path, default=SOCKET)
    options = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    try:
        if options.command == "explore":
            explore(options)
        elif options.command == "clear":
            clear(options)
        elif options.command == "report":
            print(json.dumps(summary(Ledger.reading(options.ledger)), indent=2))
        elif options.command == "convergence":
            print(json.dumps(convergence(options.ledger), indent=2))
        else:
            for line in Ledger.reading(options.ledger).export():
                print(line)
    except Unusable as error:
        print(f"engine: {error}", file=sys.stderr)
        return 2
    except Late as error:
        print(f"engine: {error}. What is known is kept, the rest stays unknown, and the"
              " points are removed", file=sys.stderr)
        return 1
    except ClusterError as error:
        print(f"engine: {error}; run the same command to go on", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("engine: stopped; run the same command to go on", file=sys.stderr)
        return 130
    return 0


if __name__ == "__main__":
    sys.exit(main())
