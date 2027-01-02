"""Where copies of a busy nginx beat plain restarts: reads the lines of
scripts/test-busy.sh, of several hosts, and prints the comparison, the model and
its error, by the rules that docs/BUSY.md set before the first run.

The model:  plain  = futures x (a + b x preparation)
            copies = fixed + preparation + futures x (c + d x open connections)
usage: breakeven.py FILE..."""
import json
import statistics
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "nginx-start"))
from busy import customers_of  # noqa: E402
from record import differences  # noqa: E402
from summary import best, read, settings  # noqa: E402

LESS = 0.10                               # a win is at least so much less time
LEARNT = ("open-20 now 53", "open-400 now 53", "open-1600 now 53")
ALONE = 3                                 # futures run one at a time, to time the preparation
FUTURES = (6, 16, 53, 95)


def winner(plain, copies):
    """Who wins: "plain", "copies", "tie", or "not complete" when a host has only one way.
    `plain` and `copies` map each host to its seconds."""
    hosts = plain.keys() & copies.keys()
    if len(hosts) < len(plain.keys() | copies.keys()):
        return "not complete"
    middle = {"plain": statistics.median(plain.values()), "copies": statistics.median(copies.values())}
    first, second = sorted(middle, key=middle.get)
    faster = {"plain": plain, "copies": copies}
    every = all(faster[first][host] < faster[second][host] for host in hosts)
    return first if every and middle[first] <= (1 - LESS) * middle[second] else "tie"


def by_host(wholes, how, way, at_once):
    """{host: seconds} of one way at one setting."""
    return {row["run"]: row["seconds"] for row in wholes
            if (row["how"], row["way"], row["at_once"]) == (how, way, at_once)}


def points(rows, wholes):
    """One row for each state, upgrade and number of futures: both ways at their best."""
    found = {}
    for how, ways in best([row for row in rows if row["at_once"] > 1]).items():
        if {"plain", "copies"} <= ways.keys():
            each = {way: by_host(wholes, how, way, ways[way]["at_once"]) for way in ("plain", "copies")}
            found[how] = {**{way: {part: ways[way][part] for part in
                                   ("at_once", "seconds", "processor_seconds", "memory", "parts", "unknown")}
                             for way in each}, "wins": winner(**each),
                          "plain_needs_times_what_copies_need": round(
                              ways["plain"]["seconds"]["median"] / ways["copies"]["seconds"]["median"], 2)}
    return found


def preparations(rows):
    """For each state, the seconds to make it once with nothing beside it."""
    return {row["how"].split()[0]: round(row["parts"]["nginx"] + row["parts"]["customers"], 3)
            for row in rows if row["way"] == "plain" and row["at_once"] == 1}


def line(xs, ys):
    """The straight line through these points, by least squares: its start and its slope."""
    slope, start = statistics.linear_regression(xs, ys)
    return start, slope


def learn(compared, rows, prepared):
    """The model, from the points of LEARNT and no others. All of them have 53 futures."""
    states = [how.split()[0] for how in LEARNT]
    ready, staying = [prepared[state] for state in states], [customers_of(state)[0] for state in states]
    copies = [next(row for row in rows if (row["how"], row["way"], row["at_once"]) ==
                   (how, "copies", compared[how]["copies"]["at_once"])) for how in LEARNT]
    stage = lambda row, *names: sum(row["stages"][name]["seconds"]["median"] for name in names)  # noqa: E731
    a, b = line(ready, [compared[how]["plain"]["seconds"]["median"] / 53 for how in LEARNT])
    c, d = line(staying, [stage(row, "futures") / 53 for row in copies])
    fixed = statistics.median(stage(row, "prepare", "save", "end") - own for row, own in zip(copies, ready))
    start, each = line(staying, ready)
    return {"a": a, "b": b, "c": c, "d": d, "fixed": fixed,
            "preparation_of_open": {"start": start, "each": each}}


def plain_seconds(model, futures, ready):
    """What the model says of plain restarts. `ready` is the time to prepare the state once."""
    return futures * (model["a"] + model["b"] * ready)


def copies_seconds(model, futures, ready, staying):
    """What the model says of copies. `staying` is the number of open connections."""
    return model["fixed"] + ready + futures * (model["c"] + model["d"] * staying)


def check(model, compared, prepared):
    """The model against each point that it was not made from."""
    found = []
    for how, point in compared.items():
        state, upgrade, futures = how.split()
        if how in LEARNT or upgrade != "now":
            continue
        ready, staying = prepared[state], customers_of(state)[0]
        said = {"plain": plain_seconds(model, int(futures), ready),
                "copies": copies_seconds(model, int(futures), ready, staying)}
        found += [{"how": how, "way": way, "model": round(seconds, 1), "measured": point[way]["seconds"]["median"],
                   "error": round(seconds / point[way]["seconds"]["median"] - 1, 3)} for way, seconds in said.items()]
    return found


def even_preparation(model, futures, open_ones):
    """Seconds of preparation from which copies take less time. 0: always, None: never.
    `open_ones`: the preparation comes from open connections, which cost copies
    again in each future. Otherwise from customers who have left."""
    start, each = model["preparation_of_open"]["start"], model["preparation_of_open"]["each"]
    again, base = (model["d"] / each, -start) if open_ones else (0, customers_of("past-0")[0] * model["d"])
    # futures (a + b p) = fixed + p + futures (c + again (p + base)), for open ones
    constant = model["c"] + (again * base if open_ones else base)
    gain = futures * (model["b"] - again) - 1
    return round(max(0.0, (model["fixed"] + futures * (constant - model["a"])) / gain), 2) if gain > 0 else None


def even_futures(model, ready, staying):
    """Futures from which copies take less time, or None: never."""
    gain = plain_seconds(model, 1, ready) - (copies_seconds(model, 1, ready, staying) - model["fixed"] - ready)
    return round((model["fixed"] + ready) / gain, 1) if gain > 0 else None


def main(*paths):
    """The whole comparison. The model is left out when a point of LEARNT is missing."""
    lines = [one for path in paths for one in read(path)]
    of = lambda kind: [one for one in lines if one["kind"] == kind]  # noqa: E731
    wholes, futures = of("whole"), of("future")
    rows = settings(wholes, futures)
    compared, prepared = points(rows, wholes), preparations(rows)
    found = {"hosts": of("host"), "preparation_seconds": prepared, "compared": compared,
             "verdicts_compared": len(futures), "futures_that_differ": differences(futures), "settings": rows}
    if set(LEARNT) <= compared.keys():
        model = learn(compared, rows, prepared)
        checked = check(model, compared, prepared)
        found |= {"model": model, "checked": checked,
                  "largest_error": max((abs(one["error"]) for one in checked), default=None),
                  "copies_win_from_seconds_of_preparation": {
                      kind: {count: even_preparation(model, count, kind == "open") for count in FUTURES}
                      for kind in ("open", "past")},
                  "copies_win_from_futures": {state: even_futures(model, ready, customers_of(state)[0])
                                              for state, ready in prepared.items()}}
    return found


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    print(json.dumps(main(*sys.argv[1:]), indent=1))
