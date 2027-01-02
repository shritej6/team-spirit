"""A second model, made from every point of the first measurement, and its check
against a second one: docs/BUSY.md, "A closer look".
usage: closer.py FIRST.json              prints the model, its break-even and what it says of NEXT
       closer.py FIRST.json SECOND.json  checks that against the second measurement"""
import json
import sys
from pathlib import Path

from busy import customers_of

NEXT = ("open-200 now 53", "past-300 now 53", "past-4000 now 6", "past-4000 now 16",
        "past-1000 now 16", "open-1600 now 26", "open-400 now 30")
MOST = 100.0                              # seconds of preparation: no break-even is looked for above


def solve(rows, values):
    """The numbers x for which rows * x is nearest to values, by least squares: the normal
    equations, solved by elimination."""
    size = len(rows[0])
    table = [[sum(row[i] * row[j] for row in rows) for j in range(size)]
             + [sum(row[i] * value for row, value in zip(rows, values))] for i in range(size)]
    for at in range(size):
        pivot = max(range(at, size), key=lambda i: abs(table[i][at]))
        table[at], table[pivot] = table[pivot], table[at]
        for i in range(size):
            if i != at:
                share = table[i][at] / table[at][at]
                table[i] = [one - share * other for one, other in zip(table[i], table[at])]
    return [table[i][size] / table[i][i] for i in range(size)]


def terms(how, prepared):
    """What the seconds of a point are made of: the factors for plain, those for copies, and
    the time to prepare. Copies also need that time once, so it has no factor to find."""
    state, _, count = how.split()
    futures, ready, staying = int(count), prepared[state], customers_of(state)[0]
    return [futures, futures * ready, futures * staying], [1, futures, futures * staying, staying], ready


def learn(first):
    """The model from every point with the shield of now. Every point counts alike, so each is
    divided by its seconds: the error is then a share and not a number of seconds."""
    prepared, rows = first["preparation_seconds"], {"plain": [], "copies": []}
    for how, point in first["compared"].items():
        if how.split()[1] != "now":
            continue
        plain, copies, ready = terms(how, prepared)
        took = {way: point[way]["seconds"]["median"] for way in rows}
        rows["plain"].append(([one / took["plain"] for one in plain], 1))
        rows["copies"].append(([one / took["copies"] for one in copies], 1 - ready / took["copies"]))
    return {way: solve(*map(list, zip(*of))) for way, of in rows.items()}


def says(model, how, prepared):
    """The seconds of both ways for one point, and how many times the time of copies plain needs."""
    plain, copies, ready = terms(how, prepared)
    took = {"plain": sum(map(float.__mul__, model["plain"], map(float, plain))),
            "copies": ready + sum(map(float.__mul__, model["copies"], map(float, copies)))}
    return {**{way: round(seconds, 1) for way, seconds in took.items()}, "times": round(took["plain"] / took["copies"], 2)}


def slope(prepared, kind):
    """(preparation with nobody, seconds for each further one), through the two ends."""
    ends = {"open": ("open-20", "open-1600"), "past": ("open-20", "past-4000")}[kind]
    numbers = [customers_of(ends[0])[kind == "past"], customers_of(ends[1])[kind == "past"]]
    each = (prepared[ends[1]] - prepared[ends[0]]) / (numbers[1] - numbers[0])
    return prepared[ends[0]] - each * numbers[0], each


def even_preparation(model, prepared, kind, futures):
    """Seconds of preparation from which copies take less time, and the customers that make
    them. None if that is above MOST."""
    start, each = slope(prepared, kind)

    def wins(number):
        """Whether copies take less time with so many customers."""
        state = f"{kind}-{number}"
        said = says(model, f"{state} now {futures}", {state: start + each * number})
        return said["times"] > 1
    low, high = 0, int(MOST / each)
    if not wins(high):
        return None
    while high - low > 1:
        middle = (low + high) // 2
        low, high = (low, middle) if wins(middle) else (middle, high)
    return {"seconds": round(start + each * high, 2), "customers": high}


def even_futures(model, prepared, state):
    """The least number of futures, up to 1,000, with which copies take less time."""
    return next((count for count in range(1, 1001)
                 if says(model, f"{state} now {count}", prepared)["times"] > 1), None)


def expected(first):
    """What the model says of each point of NEXT. A state that was not measured gets its time
    to prepare from the line through the measured ones."""
    prepared = dict(first["preparation_seconds"])
    for state in {how.split()[0] for how in NEXT} - prepared.keys():
        kind = state.partition("-")[0]
        start, each = slope(prepared, kind)
        prepared[state] = start + each * customers_of(state)[kind == "past"]
    return {how: says(learn(first), how, prepared) for how in NEXT}


def main(first, second=None):
    """The model and its break-even. With a second measurement, also its error there."""
    first = json.loads(Path(first).read_text())
    model, prepared = learn(first), first["preparation_seconds"]
    found = {"model": model, "expected": expected(first),
             "even_preparation": {kind: {count: even_preparation(model, prepared, kind, count)
                                         for count in (6, 16, 53, 95)} for kind in ("open", "past")},
             "even_futures": {state: even_futures(model, prepared, state) for state in prepared}}
    if second:
        measured = json.loads(Path(second).read_text())["compared"]
        found["checked"] = {how: {"said": said["times"], "measured": measured[how]["plain_needs_times_what_copies_need"],
                                  "error": round(said["times"] / measured[how]["plain_needs_times_what_copies_need"] - 1, 3),
                                  "wins": measured[how]["wins"]} for how, said in found["expected"].items()}
        found["largest_error"] = max(abs(one["error"]) for one in found["checked"].values())
    return found


if __name__ == "__main__":
    if len(sys.argv) not in (2, 3):
        sys.exit(__doc__)
    print(json.dumps(main(*sys.argv[1:]), indent=1))
